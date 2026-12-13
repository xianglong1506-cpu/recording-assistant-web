import AVFoundation
import Foundation
import Speech

struct HelperConfig {
    var outputPath: String = ""
    var localeId: String = "zh-CN"
    var onDevice: Bool = true
    var hints: [String] = []
    var showVersion: Bool = false
}

func parseArgs() -> HelperConfig {
    var cfg = HelperConfig()
    let args = CommandLine.arguments
    var i = 1
    while i < args.count {
        let a = args[i]
        if a == "--output", i + 1 < args.count {
            cfg.outputPath = args[i + 1]
            i += 2
        } else if a == "--locale", i + 1 < args.count {
            cfg.localeId = args[i + 1]
            i += 2
        } else if a == "--on-device", i + 1 < args.count {
            cfg.onDevice = (args[i + 1] != "0" && args[i + 1].lowercased() != "false")
            i += 2
        } else if a == "--hints", i + 1 < args.count {
            let raw = args[i + 1]
            let seps = CharacterSet(charactersIn: ",，;；\n\r")
            cfg.hints = raw
                .components(separatedBy: seps)
                .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
                .filter { !$0.isEmpty }
            i += 2
        } else if a == "--version" || a == "--help" {
            cfg.showVersion = true
            i += 1
        } else {
            i += 1
        }
    }
    return cfg
}

let outputLock = NSLock()
func emitJSON(_ dict: [String: Any]) {
    outputLock.lock()
    defer { outputLock.unlock() }
    if let data = try? JSONSerialization.data(withJSONObject: dict, options: []),
       let str = String(data: data, encoding: .utf8) {
        print(str)
        fflush(stdout)
    }
}

final class SpeechRecorder {
    let config: HelperConfig
    let recognizer: SFSpeechRecognizer
    let engine = AVAudioEngine()
    let stateQueue = DispatchQueue(label: "com.local.meeting-workbench.speech.state")
    let writeQueue = DispatchQueue(label: "com.local.meeting-workbench.speech.write")

    var audioFile: AVAudioFile?
    var converter: AVAudioConverter?
    var targetFormat: AVAudioFormat?

    var currentRequest: SFSpeechAudioBufferRecognitionRequest?
    var currentTask: SFSpeechRecognitionTask?
    var sessionStartDate = Date()
    var roundStartSec: Double = 0.0
    var firstSpeechSec: Double? = nil
    var roundStartDate = Date()
    var lastPartialText: String = ""
    var lastPartialAt = Date.distantPast
    var lastEmitPartialAt = Date.distantPast
    var lastEmitLevelAt = Date.distantPast
    var isStopping: Bool = false
    var watchdogTimer: DispatchSourceTimer?

    init(config: HelperConfig, recognizer: SFSpeechRecognizer) {
        self.config = config
        self.recognizer = recognizer
    }

    func elapsedSec() -> Double {
        return max(0.0, Date().timeIntervalSince(sessionStartDate))
    }

    private func computeNormalizedLevel(_ buffer: AVAudioPCMBuffer) -> Double {
        let frameLength = Int(buffer.frameLength)
        if frameLength <= 0 { return 0.0 }
        var sumSq: Double = 0.0
        if let chData = buffer.floatChannelData {
            let samples = chData[0]
            let step = max(1, frameLength / 256)
            var count = 0
            var idx = 0
            while idx < frameLength {
                let s = Double(samples[idx])
                sumSq += s * s
                count += 1
                idx += step
            }
            if count == 0 { return 0.0 }
            let rms = sqrt(sumSq / Double(count))
            if rms <= 1e-7 { return 0.0 }
            let db = 20.0 * log10(rms)
            let norm = (db + 55.0) / 50.0
            return min(1.0, max(0.0, norm))
        }
        return 0.0
    }

    func start() throws {
        let outURL = URL(fileURLWithPath: config.outputPath)
        try FileManager.default.createDirectory(at: outURL.deletingLastPathComponent(), withIntermediateDirectories: true)
        if FileManager.default.fileExists(atPath: outURL.path) {
            try? FileManager.default.removeItem(at: outURL)
        }

        let inputNode = engine.inputNode
        let inputFormat = inputNode.outputFormat(forBus: 0)
        if inputFormat.sampleRate <= 0 || inputFormat.channelCount == 0 {
            throw NSError(domain: "SpeechRecorder", code: 1, userInfo: [NSLocalizedDescriptionKey: "未检测到可用的麦克风输入设备"])
        }

        let wavSettings: [String: Any] = [
            AVFormatIDKey: kAudioFormatLinearPCM,
            AVSampleRateKey: 16000.0,
            AVNumberOfChannelsKey: 1,
            AVLinearPCMBitDepthKey: 16,
            AVLinearPCMIsFloatKey: false,
            AVLinearPCMIsBigEndianKey: false,
            AVLinearPCMIsNonInterleaved: false,
        ]
        guard let dstFmt = AVAudioFormat(settings: wavSettings) else {
            throw NSError(domain: "SpeechRecorder", code: 2, userInfo: [NSLocalizedDescriptionKey: "无法初始化 16kHz WAV 格式"])
        }
        self.targetFormat = dstFmt
        self.converter = AVAudioConverter(from: inputFormat, to: dstFmt)
        self.audioFile = try AVAudioFile(forWriting: outURL, settings: wavSettings, commonFormat: .pcmFormatInt16, interleaved: true)

        sessionStartDate = Date()
        startNewRecognitionRound()

        inputNode.installTap(onBus: 0, bufferSize: 2048, format: inputFormat) { [weak self] buffer, _ in
            guard let self = self else { return }
            let lvl = self.computeNormalizedLevel(buffer)
            self.stateQueue.async {
                if self.isStopping { return }
                self.currentRequest?.append(buffer)
                let now = Date()
                if now.timeIntervalSince(self.lastEmitLevelAt) >= 0.10 {
                    self.lastEmitLevelAt = now
                    emitJSON([
                        "type": "level",
                        "value": round(lvl * 1000.0) / 1000.0,
                    ])
                }
            }
            self.writeConvertedBuffer(buffer)
        }

        engine.prepare()
        try engine.start()
        startWatchdog()
        emitJSON([
            "type": "ready",
            "on_device": recognizer.supportsOnDeviceRecognition && config.onDevice,
            "locale": config.localeId,
            "hints_count": config.hints.count,
        ])
    }

    private func writeConvertedBuffer(_ buffer: AVAudioPCMBuffer) {
        guard let converter = self.converter, let dstFmt = self.targetFormat else { return }
        writeQueue.async { [weak self] in
            guard let self = self, !self.isStopping, let file = self.audioFile else { return }
            let ratio = dstFmt.sampleRate / buffer.format.sampleRate
            let outCapacity = AVAudioFrameCount(max(1, Int(Double(buffer.frameLength) * ratio) + 64))
            guard let outBuf = AVAudioPCMBuffer(pcmFormat: dstFmt, frameCapacity: outCapacity) else { return }
            var provided = false
            var err: NSError?
            let status = converter.convert(to: outBuf, error: &err) { _, outStatus in
                if provided {
                    outStatus.pointee = .noDataNow
                    return nil
                }
                provided = true
                outStatus.pointee = .haveData
                return buffer
            }
            if status != .error && outBuf.frameLength > 0 {
                try? file.write(from: outBuf)
            }
        }
    }

    private func startNewRecognitionRound() {
        stateQueue.async { [weak self] in
            self?._startRoundOnQueue(gracefulFinishPrev: false)
        }
    }

    private func _startRoundOnQueue(gracefulFinishPrev: Bool) {
        if isStopping { return }
        let prevReq = currentRequest
        let prevTask = currentTask
        currentTask = nil
        currentRequest = nil

        if gracefulFinishPrev {
            prevReq?.endAudio()
            prevTask?.finish()
        } else {
            prevReq?.endAudio()
            prevTask?.cancel()
        }

        let req = SFSpeechAudioBufferRecognitionRequest()
        req.shouldReportPartialResults = true
        req.taskHint = .dictation
        if !config.hints.isEmpty {
            req.contextualStrings = config.hints
        }
        if #available(macOS 13.0, *) {
            req.addsPunctuation = true
        }
        if config.onDevice && recognizer.supportsOnDeviceRecognition {
            req.requiresOnDeviceRecognition = true
        }

        roundStartSec = round((elapsedSec()) * 10.0) / 10.0
        firstSpeechSec = nil
        roundStartDate = Date()
        lastPartialText = ""
        lastPartialAt = Date.distantPast
        currentRequest = req

        currentTask = recognizer.recognitionTask(with: req) { [weak self] result, error in
            guard let self = self else { return }
            self.stateQueue.async {
                if self.currentRequest !== req { return }
                if let res = result {
                    let txt = res.bestTranscription.formattedString.trimmingCharacters(in: .whitespacesAndNewlines)
                    let segStart = self.firstSpeechSec ?? self.roundStartSec
                    if res.isFinal {
                        if !txt.isEmpty {
                            let endSec = max(segStart, round(self.elapsedSec() * 10.0) / 10.0)
                            emitJSON([
                                "type": "final",
                                "start": segStart,
                                "end": endSec,
                                "text": txt,
                            ])
                        }
                        self.lastPartialText = ""
                        self.firstSpeechSec = nil
                        if !self.isStopping {
                            self._startRoundOnQueue(gracefulFinishPrev: true)
                        }
                        return
                    } else if !txt.isEmpty {
                        if self.firstSpeechSec == nil {
                            self.firstSpeechSec = round(self.elapsedSec() * 10.0) / 10.0
                        }
                        self.lastPartialText = txt
                        self.lastPartialAt = Date()
                        if Date().timeIntervalSince(self.lastEmitPartialAt) >= 0.15 {
                            self.lastEmitPartialAt = Date()
                            emitJSON([
                                "type": "partial",
                                "start": self.firstSpeechSec ?? self.roundStartSec,
                                "text": txt,
                            ])
                        }
                    }
                }
                if let err = error {
                    // If round ended with error (e.g. silence or timeout), flush partial if any and roll
                    let partial = self.lastPartialText.trimmingCharacters(in: .whitespacesAndNewlines)
                    if !partial.isEmpty && !self.isStopping {
                        let segStart = self.firstSpeechSec ?? self.roundStartSec
                        let endSec = max(segStart, round(self.elapsedSec() * 10.0) / 10.0)
                        emitJSON([
                            "type": "final",
                            "start": segStart,
                            "end": endSec,
                            "text": partial,
                        ])
                        self.lastPartialText = ""
                        self.firstSpeechSec = nil
                    }
                    if !self.isStopping {
                        DispatchQueue.global().asyncAfter(deadline: .now() + 0.12) {
                            self.stateQueue.async {
                                if self.currentRequest === req && !self.isStopping {
                                    self._startRoundOnQueue(gracefulFinishPrev: true)
                                }
                            }
                        }
                    } else {
                        _ = err
                    }
                }
            }
        }
    }

    private func startWatchdog() {
        let timer = DispatchSource.makeTimerSource(queue: stateQueue)
        timer.schedule(deadline: .now() + 0.5, repeating: 0.5)
        timer.setEventHandler { [weak self] in
            guard let self = self, !self.isStopping else { return }
            let roundAge = Date().timeIntervalSince(self.roundStartDate)
            let idleAfterSpeech = Date().timeIntervalSince(self.lastPartialAt)
            let hasText = !self.lastPartialText.isEmpty
            let trimmed = self.lastPartialText.trimmingCharacters(in: .whitespacesAndNewlines)
            let endsWithPunct = trimmed.hasSuffix("。") || trimmed.hasSuffix("？") || trimmed.hasSuffix("！") || trimmed.hasSuffix(".") || trimmed.hasSuffix("?") || trimmed.hasSuffix("!")
            let shouldCommit =
                (hasText && endsWithPunct && idleAfterSpeech >= 1.2) ||
                (hasText && idleAfterSpeech >= 1.5) ||
                (trimmed.count >= 45 && idleAfterSpeech >= 1.0) ||
                (hasText && roundAge >= 25.0) ||
                (roundAge >= 55.0)
            if shouldCommit {
                let textToEmit = self.lastPartialText.trimmingCharacters(in: .whitespacesAndNewlines)
                if !textToEmit.isEmpty {
                    let segStart = self.firstSpeechSec ?? self.roundStartSec
                    let endSec = max(segStart, round(self.elapsedSec() * 10.0) / 10.0)
                    emitJSON([
                        "type": "final",
                        "start": segStart,
                        "end": endSec,
                        "text": textToEmit,
                    ])
                }
                self.lastPartialText = ""
                self.firstSpeechSec = nil
                self._startRoundOnQueue(gracefulFinishPrev: true)
            }
        }
        timer.resume()
        watchdogTimer = timer
    }

    func stopGracefully() {
        stateQueue.sync {
            if isStopping { return }
            isStopping = true
            watchdogTimer?.cancel()
            watchdogTimer = nil
            currentRequest?.endAudio()
            let leftover = lastPartialText.trimmingCharacters(in: .whitespacesAndNewlines)
            if !leftover.isEmpty {
                let segStart = firstSpeechSec ?? roundStartSec
                let endSec = max(segStart, round(elapsedSec() * 10.0) / 10.0)
                emitJSON([
                    "type": "final",
                    "start": segStart,
                    "end": endSec,
                    "text": leftover,
                ])
                lastPartialText = ""
                firstSpeechSec = nil
            }
            currentTask?.finish()
            currentTask = nil
            currentRequest = nil
        }

        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        writeQueue.sync {
            self.audioFile = nil
        }
        emitJSON(["type": "stopped"])
    }
}

let cfg = parseArgs()
if cfg.showVersion {
    emitJSON(["type": "version", "version": "2.0", "features": ["hints", "level", "tuned_watchdog"]])
    exit(0)
}
if cfg.outputPath.isEmpty {
    emitJSON(["type": "error", "message": "缺少 --output 参数"])
    exit(1)
}

let authSem = DispatchSemaphore(value: 0)
var authStatus: SFSpeechRecognizerAuthorizationStatus = .notDetermined
SFSpeechRecognizer.requestAuthorization { st in
    authStatus = st
    authSem.signal()
}
authSem.wait()

if authStatus != .authorized {
    emitJSON([
        "type": "error",
        "message": "未获得系统语音识别权限，请在「系统设置 → 隐私与安全性 → 语音识别」中允许「录音助手」。",
    ])
    exit(2)
}

guard let recognizer = SFSpeechRecognizer(locale: Locale(identifier: cfg.localeId)), recognizer.isAvailable else {
    emitJSON(["type": "error", "message": "系统语音识别服务当前不可用（locale: \(cfg.localeId)）"])
    exit(3)
}

let recorder = SpeechRecorder(config: cfg, recognizer: recognizer)
do {
    try recorder.start()
} catch {
    emitJSON(["type": "error", "message": "启动录音或语音识别失败：\(error.localizedDescription)"])
    exit(4)
}

signal(SIGTERM, SIG_IGN)
signal(SIGINT, SIG_IGN)
let sigTerm = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
sigTerm.setEventHandler {
    recorder.stopGracefully()
    exit(0)
}
sigTerm.resume()

let sigInt = DispatchSource.makeSignalSource(signal: SIGINT, queue: .main)
sigInt.setEventHandler {
    recorder.stopGracefully()
    exit(0)
}
sigInt.resume()

DispatchQueue.global(qos: .userInitiated).async {
    while let line = readLine() {
        let cmd = line.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if cmd == "stop" || cmd == "quit" {
            recorder.stopGracefully()
            exit(0)
        }
    }
    recorder.stopGracefully()
    exit(0)
}

RunLoop.main.run()
