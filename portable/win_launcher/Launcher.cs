using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("录音分析助手")]
[assembly: AssemblyDescription("录音分析助手 — 沉浸式本地工作台")]
[assembly: AssemblyProduct("录音分析助手")]

internal static class Program
{
    [STAThread]
    private static int Main(string[] args)
    {
        bool debugMode = false;
        if (args != null)
        {
            foreach (string a in args)
            {
                if (string.Equals(a, "--debug", StringComparison.OrdinalIgnoreCase))
                {
                    debugMode = true;
                }
            }
        }

        string rootDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\', '/');
        string nestedApp = Path.Combine(rootDir, "app");
        string appDir = Directory.Exists(nestedApp) ? nestedApp : rootDir;
        string startScript = Path.Combine(appDir, "portable", "start_web.py");

        string pyw = Path.Combine(appDir, "python", "pythonw.exe");
        string py = Path.Combine(appDir, "python", "python.exe");
        string exePath = debugMode ? (File.Exists(py) ? py : pyw) : (File.Exists(pyw) ? pyw : py);

        if (!File.Exists(startScript) || string.IsNullOrEmpty(exePath) || !File.Exists(exePath))
        {
            MessageBox.Show(
                "未找到完整的程序目录（app\\python）。\n\n" +
                "如果您是在压缩包预览窗口中直接双击的，请先右键压缩包选择「全部解压缩」，\n" +
                "然后双击解压后文件夹里的「录音分析助手.exe」。",
                "录音分析助手",
                MessageBoxButtons.OK,
                MessageBoxIcon.Warning
            );
            return 1;
        }

        // 免安装版首次运行时，静默在桌面补建一次带图标快捷方式（安装版由安装程序处理，跳过）
        EnsurePortableDesktopShortcutOnce(rootDir, appDir);

        try
        {
            ProcessStartInfo psi = new ProcessStartInfo
            {
                FileName = exePath,
                Arguments = "\"" + startScript + "\"",
                WorkingDirectory = appDir,
                UseShellExecute = false,
                CreateNoWindow = !debugMode,
                WindowStyle = debugMode ? ProcessWindowStyle.Normal : ProcessWindowStyle.Hidden
            };
            if (!debugMode)
            {
                psi.EnvironmentVariables["WORKBENCH_SILENT"] = "1";
            }

            Process proc = Process.Start(psi);
            if (proc == null)
            {
                throw new InvalidOperationException("系统未能启动后台服务进程。");
            }
            return 0;
        }
        catch (Exception ex)
        {
            string logHint = Path.Combine(appDir, "data", "startup.log");
            MessageBox.Show(
                "启动录音分析助手失败：\n" + ex.Message + "\n\n" +
                "可查看日志排查：\n" + logHint,
                "录音分析助手 — 启动失败",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error
            );
            return 1;
        }
    }

    private static void EnsurePortableDesktopShortcutOnce(string rootDir, string appDir)
    {
        try
        {
            // 若由 Inno Setup 安装版部署，不重复创建桌面快捷方式
            if (File.Exists(Path.Combine(appDir, ".installed")))
            {
                return;
            }
            string dataDir = Path.Combine(appDir, "data");
            string marker = Path.Combine(dataDir, ".desktop_shortcut_done");
            if (File.Exists(marker))
            {
                return;
            }

            string desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            string lnkPath = Path.Combine(desktop, "录音分析助手.lnk");
            string selfExe = Assembly.GetExecutingAssembly().Location;

            if (!File.Exists(lnkPath) && !string.IsNullOrEmpty(selfExe) && File.Exists(selfExe))
            {
                Type shellType = Type.GetTypeFromProgID("WScript.Shell");
                if (shellType != null)
                {
                    object shell = Activator.CreateInstance(shellType);
                    object shortcut = shellType.InvokeMember(
                        "CreateShortcut",
                        BindingFlags.InvokeMethod,
                        null,
                        shell,
                        new object[] { lnkPath }
                    );
                    Type scType = shortcut.GetType();
                    scType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, shortcut, new object[] { selfExe });
                    scType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, shortcut, new object[] { rootDir });
                    scType.InvokeMember("IconLocation", BindingFlags.SetProperty, null, shortcut, new object[] { selfExe + ",0" });
                    scType.InvokeMember("Description", BindingFlags.SetProperty, null, shortcut, new object[] { "录音分析助手" });
                    scType.InvokeMember("Save", BindingFlags.InvokeMethod, null, shortcut, null);
                }
            }

            Directory.CreateDirectory(dataDir);
            File.WriteAllText(marker, DateTime.Now.ToString("s"));
        }
        catch
        {
            // 创建快捷方式失败不影响主程序正常启动
        }
    }
}
