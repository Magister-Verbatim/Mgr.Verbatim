using System;
using System.Linq;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Magister Verbatim")]
[assembly: AssemblyProduct("Magister Verbatim")]
[assembly: AssemblyDescription("offline interview transcriptions")]
[assembly: AssemblyVersion("0.7.2.0")]
[assembly: AssemblyFileVersion("0.7.2.1")]
[assembly: AssemblyInformationalVersion("0.7.2+setup.20261210.1")]
[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]

internal static class OnlineSetup
{
    private const string ProductTitle = "Magister Verbatim";
    private const string ProductVersion = "0.7.2";
    private const string ProductSlogan = "on the record, off the cloud";
    private const string PackageName = "Magister-Verbatim";
    // Same product family as tools/build_test_msi.py; excludes QA packages.
    private const string UpgradeCode = "{DB2664A3-E800-533B-9703-25DF2312C781}";

    [DllImport("kernel32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool IsProcessorFeaturePresent(uint processorFeature);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr SendMessageW(IntPtr window, uint message, IntPtr value, IntPtr extra);

    [DllImport("msi.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern uint MsiEnumRelatedProductsW(string upgradeCode, uint reserved, uint index, StringBuilder productCode);

    [DllImport("msi.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern int MsiQueryProductStateW(string productCode);

    [DllImport("msi.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern uint MsiOpenProductW(string productCode, out uint handle);
    [DllImport("msi.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern uint MsiDoActionW(uint handle, string action);
    [DllImport("msi.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern uint MsiGetPropertyW(uint handle, string name, StringBuilder value, ref uint length);
    [DllImport("msi.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
    private static extern uint MsiSetPropertyW(uint handle, string name, string value);
    [DllImport("msi.dll", ExactSpelling = true)]
    private static extern uint MsiCloseHandle(uint handle);
    [DllImport("msi.dll", ExactSpelling = true)]
    private static extern uint MsiSetInternalUI(uint level, IntPtr owner);
    [DllImport("ole32.dll", ExactSpelling = true)]
    private static extern int CoInitializeEx(IntPtr reserved, uint mode);
    [DllImport("ole32.dll", ExactSpelling = true)]
    private static extern void CoUninitialize();

    private sealed class RemovalPlan
    {
        internal string Directory, Hash, DataRoot, ResultsRoot;
    }

    private static void CheckMsi(uint result, string operation)
    {
        if (result != 0) throw new InvalidOperationException(operation + ". Kod Windows Installer: " + result);
    }

    private static string MsiProperty(uint handle, string name)
    {
        uint length = 1024;
        var value = new StringBuilder((int)length);
        uint result = MsiGetPropertyW(handle, name, value, ref length);
        if (result == 234)
        {
            value = new StringBuilder((int)++length);
            result = MsiGetPropertyW(handle, name, value, ref length);
        }
        CheckMsi(result, "Nie można odczytać ustawienia " + name);
        return value.ToString();
    }

    private static void PlanAction(uint handle, string action)
    {
        uint result = MsiDoActionW(handle, action);
        // The installed text-script actions have no explicit function return.
        // MsiDoAction reports 1626 for their empty return; their output below
        // still has to prove successful preparation or explicit confirmation.
        if (result != 1626) CheckMsi(result, "Nie można przygotować odinstalowania: " + action);
    }

    private static RemovalPlan PrepareRemovalSession(uint handle, bool configure)
    {
        bool retain = false;
        string modules = Environment.GetEnvironmentVariable("PSModulePath");
        Environment.SetEnvironmentVariable("PSModulePath", Path.Combine(Environment.SystemDirectory, "WindowsPowerShell", "v1.0", "Modules"));
        try
        {
            // Only costing and the existing plan dialog are invoked here.
            // InstallUISequence (including MainDlg) and ExecuteAction never run.
            foreach (string action in new[] { "AppSearch", "CostInitialize", "FileCost", "CostFinalize" })
                CheckMsi(MsiDoActionW(handle, action), "Nie można przygotować odinstalowania: " + action);
            PlanAction(handle, "PrepareWork");
            string work = MsiProperty(handle, "MSIWORKDIR");
            if (string.IsNullOrEmpty(work) || !File.Exists(Path.Combine(work, "maintenance_msi.ps1")))
                throw new IOException("Nie przygotowano wyboru zakresu odinstalowania.");
            string results = MsiProperty(handle, "RESULTSROOT");
            if (results.StartsWith("[PersonalFolder]", StringComparison.Ordinal))
                CheckMsi(MsiSetPropertyW(handle, "RESULTSROOT", MsiProperty(handle, "PersonalFolder") + results.Substring(16)), "Nie można ustalić katalogu wyników");
            if (!configure) return null;
            // Launch the existing plan UI from the interactive client. The MSI
            // script's WScript.Run(..., 0, true) can hide its first WinForms
            // dialog indefinitely; a no-console process leaves GUI visible.
            using (Process process = Process.Start(ConfigureRemovalCommand(handle, work)))
            {
                bool visible = false;
                var started = Stopwatch.StartNew();
                while (!process.WaitForExit(300))
                {
                    process.Refresh();
                    visible |= process.MainWindowHandle != IntPtr.Zero;
                    if (!visible && started.Elapsed.TotalSeconds > 45)
                    {
                        // This child only selects a plan; killing it cannot
                        // execute removal. Never terminate the MSI transaction.
                        process.Kill(); process.WaitForExit();
                        throw new IOException("Nie udało się wyświetlić okna wyboru zakresu. Niczego nie usunięto. Uruchom instalator ponownie.");
                    }
                }
                if (process.ExitCode == 2 || process.ExitCode == 1602) return null;
                if (process.ExitCode != 0) throw new IOException("Nie można wyświetlić wyboru zakresu odinstalowania. Kod: " + process.ExitCode);
            }
            CheckMsi(MsiSetPropertyW(handle, "CLEANUPHASH", File.ReadAllText(Path.Combine(work, "plan.sha256"), Encoding.ASCII).Trim()), "Nie można odczytać planu");
            CheckMsi(MsiSetPropertyW(handle, "USERDATAROOT", File.ReadAllText(Path.Combine(work, "data-root.txt"), Encoding.Unicode)), "Nie można odczytać katalogu danych");
            var plan = new RemovalPlan { Directory = MsiProperty(handle, "MSIWORKDIR"),
                Hash = MsiProperty(handle, "CLEANUPHASH"), DataRoot = MsiProperty(handle, "USERDATAROOT"),
                ResultsRoot = MsiProperty(handle, "RESULTSROOT") };
            ValidateRemovalPlan(plan);
            retain = true;
            return plan;
        }
        finally
        {
            if (!retain) MsiDoActionW(handle, "ClearWork");
            Environment.SetEnvironmentVariable("PSModulePath", modules);
        }
    }

    private static ProcessStartInfo ConfigureRemovalCommand(uint handle, string work)
    {
        string arguments = "-NoProfile -NonInteractive -Sta -ExecutionPolicy Bypass -File " + Quote(Path.Combine(work, "maintenance_msi.ps1")) +
            " -Action Configure -SupportDir " + Quote(work) + " -AppDir " + Quote(MsiProperty(handle, "INSTALLDIR").TrimEnd('\\')) +
            " -DataRoot " + Quote(MsiProperty(handle, "USERDATAROOT").TrimEnd('\\')) +
            " -ResultsRoot " + Quote(MsiProperty(handle, "RESULTSROOT").TrimEnd('\\')) +
            " -InitiatorSid " + Quote(System.Security.Principal.WindowsIdentity.GetCurrent().User.Value) +
            " -PlanFile " + Quote(Path.Combine(work, "plan.json"));
        if (MsiProperty(handle, "IS_QA") == "1")
        {
            arguments += " -QATest";
            string plan = MsiProperty(handle, "QATESTPLAN");
            if (!string.IsNullOrEmpty(plan)) arguments += " -TestPlanFile " + Quote(plan);
            string snapshot = MsiProperty(handle, "QA_UI_REPORT");
            if (!string.IsNullOrEmpty(snapshot)) arguments += " -InspectUiFile " + Quote(snapshot);
        }
        var command = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "WindowsPowerShell", "v1.0", "powershell.exe"), arguments)
            { UseShellExecute = false, CreateNoWindow = true };
        command.EnvironmentVariables["PSModulePath"] = Path.Combine(Environment.SystemDirectory, "WindowsPowerShell", "v1.0", "Modules");
        return command;
    }

    private static void ValidateRemovalPlan(RemovalPlan plan)
    {
        string directory = Path.GetFullPath(plan.Directory).TrimEnd(Path.DirectorySeparatorChar);
        string temporary = Path.GetFullPath(Path.GetTempPath()).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
        if (!directory.StartsWith(temporary, StringComparison.OrdinalIgnoreCase) ||
            !Path.GetFileName(directory).StartsWith("MagisterVerbatim-msi-", StringComparison.Ordinal) ||
            (File.GetAttributes(directory) & FileAttributes.ReparsePoint) != 0)
            throw new IOException("Nieprawidłowy katalog planu odinstalowania.");
        using (var hash = SHA256.Create())
        using (var stream = File.OpenRead(Path.Combine(directory, "plan.json")))
        {
            string actual = BitConverter.ToString(hash.ComputeHash(stream)).Replace("-", "");
            if (!string.Equals(actual, plan.Hash, StringComparison.OrdinalIgnoreCase))
                throw new IOException("Plan odinstalowania zmienił się po potwierdzeniu.");
        }
    }

    private static void ClearRemovalPlan(RemovalPlan plan)
    {
        if (plan == null || !System.IO.Directory.Exists(plan.Directory)) return;
        try
        {
            ValidateRemovalPlan(plan);
            foreach (string name in new[] { "maintenance_msi.ps1", "cleanup.ps1", "firewall.ps1", "cleanup-models.lock.json",
                "plan.sha256", "data-root.txt", "selected-projects.txt", "found-projects.txt", "cleanup-error.txt", "model-info.txt", "plan.json" })
                File.Delete(Path.Combine(plan.Directory, name));
            if (System.IO.Directory.GetFileSystemEntries(plan.Directory).Length == 0)
                System.IO.Directory.Delete(plan.Directory, false);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    private static string FindInstalledProduct(string upgradeCode)
    {
        for (uint index = 0; ; index++)
        {
            var product = new StringBuilder(39);
            uint result = MsiEnumRelatedProductsW(upgradeCode, 0, index, product);
            if (result == 259) return null; // ERROR_NO_MORE_ITEMS
            if (result != 0) throw new InvalidOperationException("Nie można sprawdzić instalacji Magister Verbatim. Kod Windows Installer: " + result);
            if (MsiQueryProductStateW(product.ToString()) == 5) return product.ToString();
        }
    }

    private static string PreferredInstallDirectory(bool installed)
    {
        if (installed)
        {
            using (var machine = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry64))
            using (var key = machine.OpenSubKey(@"SOFTWARE\Lewulis\MagisterVerbatim MSI"))
            {
                string registered = key == null ? null : key.GetValue("InstallDir") as string;
                if (!string.IsNullOrWhiteSpace(registered)) return registered.TrimEnd('\\');
            }
        }
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "MagisterVerbatim");
    }

    private static ProcessStartInfo MaintenanceCommand(string productCode, RemovalPlan plan)
    {
        string code = new Guid(productCode).ToString("B").ToUpperInvariant();
        ValidateRemovalPlan(plan);
        string logs = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MagisterVerbatimSetup", "logs");
        System.IO.Directory.CreateDirectory(logs);
        string log = Path.Combine(logs, "uninstall-" + DateTime.Now.ToString("yyyyMMdd-HHmmss") + "-" + Guid.NewGuid().ToString("N").Substring(0,8) + ".log");
        var command = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "msiexec.exe"),
            "/x " + code + " /qb /norestart BOOTSTRAPPED=1 MSIWORKDIR=" + Quote(plan.Directory.TrimEnd('\\')) +
            " CLEANUPHASH=" + Quote(plan.Hash) + " USERDATAROOT=" + Quote(plan.DataRoot.TrimEnd('\\')) +
            " RESULTSROOT=" + Quote(plan.ResultsRoot.TrimEnd('\\')) + " /L*v " + Quote(log)) { UseShellExecute = false, CreateNoWindow = true };
        command.EnvironmentVariables["PSModulePath"] = Path.Combine(Environment.SystemDirectory, "WindowsPowerShell", "v1.0", "Modules");
        return command;
    }

    private static int OpenMaintenance(string productCode)
    {
        int com = CoInitializeEx(IntPtr.Zero, 0);
        if (com < 0 && com != unchecked((int)0x80010106)) Marshal.ThrowExceptionForHR(com);
        uint oldUi = MsiSetInternalUI(2, IntPtr.Zero);
        uint handle = 0;
        RemovalPlan plan = null;
        try
        {
            CheckMsi(MsiOpenProductW(new Guid(productCode).ToString("B"), out handle), "Nie można otworzyć zainstalowanego Magister Verbatim");
            plan = PrepareRemovalSession(handle, true);
            MsiCloseHandle(handle); handle = 0;
            if (plan == null) return 1602;
            using (Process process = Process.Start(MaintenanceCommand(productCode, plan)))
            {
                process.WaitForExit();
                return process.ExitCode;
            }
        }
        finally
        {
            if (handle != 0) MsiCloseHandle(handle);
            ClearRemovalPlan(plan);
            MsiSetInternalUI(oldUi, IntPtr.Zero);
            if (com >= 0) CoUninitialize();
        }
    }

    private static string Quote(string path)
    {
        if (path.IndexOf('"') >= 0) throw new ArgumentException("Nieprawidłowa ścieżka.");
        return "\"" + path + "\"";
    }

    private static void Extract(string root)
    {
        string prefix = root + Path.DirectorySeparatorChar;
        using (Stream source = Assembly.GetExecutingAssembly().GetManifestResourceStream("MagisterVerbatim.Source"))
        using (ZipArchive archive = new ZipArchive(source, ZipArchiveMode.Read))
        {
            foreach (ZipArchiveEntry entry in archive.Entries)
            {
                string target = Path.GetFullPath(Path.Combine(root, entry.FullName));
                if (!target.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                    throw new IOException("Nieprawidłowa ścieżka pliku.");
                // Normalize and check containment before using the Win32 extended namespace.
                string extendedTarget = target;
                if (!target.StartsWith(@"\\?\", StringComparison.Ordinal))
                    extendedTarget = target.StartsWith(@"\\", StringComparison.Ordinal)
                        ? @"\\?\UNC\" + target.Substring(2)
                        : @"\\?\" + target;
                Directory.CreateDirectory(Path.GetDirectoryName(extendedTarget));
                using (Stream input = entry.Open())
                using (FileStream output = new FileStream(extendedTarget, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                    input.CopyTo(output);
            }
        }
    }

    private static TabPage AddDocument(TabControl tabs, string title, string resource)
    {
        var page = new TabPage(title) { Padding = new Padding(12) };
        var text = new RichTextBox
        {
            Dock = DockStyle.Fill, ReadOnly = true, DetectUrls = true,
            BorderStyle = BorderStyle.None, BackColor = SystemColors.Window, ForeColor = SystemColors.WindowText
        };
        text.LinkClicked += (sender, args) =>
        {
            Uri url;
            if (!Uri.TryCreate(args.LinkText, UriKind.Absolute, out url) || url.Scheme != "https") return;
            try
            {
                Process.Start(url.AbsoluteUri);
            }
            catch (System.ComponentModel.Win32Exception error)
            {
                MessageBox.Show(text, url.AbsoluteUri + "\n" + error.Message, ProductTitle);
            }
        };
        using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(resource))
        using (var reader = new StreamReader(stream, Encoding.UTF8))
            text.Text = reader.ReadToEnd();
        page.Controls.Add(text);
        tabs.TabPages.Add(page);
        text.Select(0, text.Lines[0].Length);
        using (var heading = new Font(tabs.Font, FontStyle.Bold)) text.SelectionFont = heading;
        text.Select(0, 0);
        return page;
    }

    private static void SaveLegalFiles(IWin32Window owner)
    {
        using (var dialog = new SaveFileDialog {
            Title = "Zapisz wykaz i teksty licencji", Filter = "Archiwum ZIP (*.zip)|*.zip",
            FileName = PackageName + "-" + ProductVersion + "-licencje.zip", DefaultExt = "zip", AddExtension = true
        })
        {
            if (dialog.ShowDialog(owner) != DialogResult.OK) return;
            try
            {
                using (Stream source = Assembly.GetExecutingAssembly().GetManifestResourceStream("MagisterVerbatim.LegalFiles"))
                using (Stream destination = File.Create(dialog.FileName))
                    source.CopyTo(destination);
            }
            catch (Exception error)
            {
                MessageBox.Show(owner, error.Message, "Nie udało się zapisać pliku");
            }
        }
    }

    private static int Prepare(string job, string cache, bool isolated, IProgress<string> progress, string computeMode, string installDirectory = null, bool releaseOnly = false)
    {
        const uint avx2InstructionsAvailable = 40;
        if (!IsProcessorFeaturePresent(avx2InstructionsAvailable))
            throw new PlatformNotSupportedException("Do instalacji Magister Verbatim potrzebny jest procesor z obsługą AVX2.");
        if (progress != null) progress.Report("source");
        string root = Path.Combine(job, "source");
        if (Directory.Exists(root)) throw new IOException("Użyj nowego katalogu przygotowania.");
        Directory.CreateDirectory(root);
        Extract(root);
        string powershell = Path.Combine(Environment.SystemDirectory, "WindowsPowerShell", "v1.0", "powershell.exe");
        string options = "-NoProfile -ExecutionPolicy Bypass -File " +
            Quote(Path.Combine(root, "installer", "prepare_windows.ps1")) + " -Cache " +
            Quote(cache) + " -ComputeMode " + Quote(computeMode) + (isolated ? " -PrepareOnly -Isolated" : releaseOnly ? " -PrepareOnly" : " -Launcher");
        if (installDirectory != null) options += " -InstallDirectory " + Quote(installDirectory);
        var info = new ProcessStartInfo(powershell, options) { UseShellExecute = false, WorkingDirectory = job };
        info.EnvironmentVariables.Remove("PSModulePath");
        string temporary = Path.Combine(job, "temp");
        Directory.CreateDirectory(temporary);
        info.EnvironmentVariables["TEMP"] = info.EnvironmentVariables["TMP"] = temporary;
        info.EnvironmentVariables["PIP_CACHE_DIR"] = Path.Combine(temporary, "pip-cache");
        info.EnvironmentVariables["MPLCONFIGDIR"] = Path.Combine(temporary, "matplotlib");
        info.EnvironmentVariables["PYINSTALLER_CONFIG_DIR"] = Path.Combine(temporary, "pyinstaller-cache");
        info.EnvironmentVariables["TORCH_HOME"] = Path.Combine(temporary, "torch");
        info.EnvironmentVariables["HF_HOME"] = Path.Combine(temporary, "huggingface");
        info.EnvironmentVariables["XDG_CACHE_HOME"] = Path.Combine(temporary, "cache");
        if (progress == null)
        {
            using (Process process = Process.Start(info))
            {
                process.WaitForExit();
                return process.ExitCode;
            }
        }

        info.CreateNoWindow = true;
        info.RedirectStandardOutput = true;
        info.RedirectStandardError = true;
        info.StandardOutputEncoding = Encoding.UTF8;
        info.StandardErrorEncoding = Encoding.UTF8;
        using (var log = new StreamWriter(Path.Combine(job, "setup.log"), false, Encoding.UTF8) { AutoFlush = true })
        using (var process = new Process { StartInfo = info })
        {
            process.OutputDataReceived += (sender, args) =>
            {
                if (args.Data == null) return;
                lock (log) log.WriteLine(args.Data);
                if (args.Data.StartsWith("MAGISTER_VERBATIM_SETUP|", StringComparison.Ordinal))
                    progress.Report(args.Data.Substring("MAGISTER_VERBATIM_SETUP|".Length));
            };
            process.ErrorDataReceived += (sender, args) =>
            {
                if (args.Data != null) lock (log) log.WriteLine(args.Data);
            };
            process.Start();
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
            process.WaitForExit();
            return process.ExitCode;
        }
    }

    internal sealed class InstallResult
    {
        internal int ExitCode;
        internal string CleanupWarning;
    }

    private static InstallResult InstallAndClean(string job, string cache, IProgress<string> progress, string installDirectory, string computeMode)
    {
        string home = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MagisterVerbatimSetup");
        return InstallWithCleanup(home, job, cache, progress,
            (installJob, installCache, isolated, report) => Prepare(installJob, installCache, isolated, report, computeMode, installDirectory));
    }

    internal static InstallResult InstallWithCleanup(string home, string job, string cache, IProgress<string> progress,
        Func<string, string, bool, IProgress<string>, int> prepare)
    {
        var workspace = new InstallationWorkspace(home, job, cache);
        var result = new InstallResult { ExitCode = prepare(job, cache, false, progress) };
        if (result.ExitCode != 0 && result.ExitCode != 3010) return result;
        if (progress != null) progress.Report("cleanup|0|1");
        try { workspace.Cleanup(progress); }
        catch (Exception error)
        {
            result.CleanupWarning = "Program jest zainstalowany, ale sprzątanie nie zostało ukończone: " + error.Message +
                " Pliki robocze: " + job;
        }
        return result;
    }

    private static void UpdateProgress(string signal, Label step, Label detail, ProgressBar progress, Label percent)
    {
        string[] parts = signal.Split('|');
        int count, total;
        int value = progress.Value;
        bool fraction = parts.Length == 3 &&
            int.TryParse(parts[1], out count) && int.TryParse(parts[2], out total) &&
            total > 0 && count >= 0 && count <= total;
        // Weighted stages refer to the entire operation, never a new 0–100 bar.
        // Some external tools only report stage boundaries, so this is an estimate.
        count = total = 0;
        if (fraction) { count = int.Parse(parts[1]); total = int.Parse(parts[2]); }
        if (parts[0] == "packages" && fraction)
        {
            step.Text = "Pobieranie składników programu";
            detail.Text = "Sprawdzone pakiety —" + count + " z " + total + ". Największe pliki mogą potrwać kilka minut.";
            value = 10 + 35 * count / total;
        }
        switch (parts[0])
        {
            case "source":
                value = 1; step.Text = "Przygotowanie instalatora";
                detail.Text = "Rozpakowywanie źródeł i przygotowanie katalogu roboczego.";
                break;
            case "python":
                value = 3;
                step.Text = "Przygotowanie środowiska Python";
                detail.Text = "Pobieranie, sprawdzanie i rozpakowywanie środowiska.";
                break;
            case "microsoft":
                value = 7;
                step.Text = "Microsoft Visual C++ Runtime";
                detail.Text = "Dokończ instalację w oknie Microsoft, jeśli się pojawi.";
                break;
            case "dependencies":
                value = 45;
                step.Text = "Przygotowanie bibliotek";
                detail.Text = "Instalator sprawdza i instaluje pobrane biblioteki.";
                break;
            case "application":
                value = 60;
                step.Text = "Budowanie aplikacji";
                detail.Text = "Instalator przygotowuje pliki programu na tym komputerze.";
                break;
            case "application-copy":
                value = fraction ? 75 + 3 * count / total : 75;
                step.Text = "Przygotowanie składników transkrypcji";
                detail.Text = "Kopiowanie bibliotek rozpoznawania mowy i redakcji tekstu.";
                break;
            case "package":
                value = 78;
                step.Text = "Tworzenie pakietu instalacyjnego";
                detail.Text = "Kompresowanie plików może potrwać kilka minut.";
                break;
            case "cabinets":
                value = fraction ? 82 + 7 * count / total : 82;
                step.Text = "Kompresowanie pakietu";
                detail.Text = "Gotowe archiwa: " + count + " z " + total + ".";
                break;
            case "uac":
                value = 90;
                step.Text = "Potwierdzenie uprawnień administratora";
                detail.Text = "Potwierdź komunikat Windows, aby rozpocząć instalację.";
                break;
            case "install":
                value = 90;
                step.Text = "Instalowanie Magister Verbatim";
                detail.Text = "Potwierdź komunikat Windows, jeśli się pojawi. Instalator skopiuje pliki i skonfiguruje zaporę.";
                break;
            case "install-files":
                value = 92;
                step.Text = "Instalowanie Magister Verbatim";
                detail.Text = "Windows kopiuje pliki aplikacji.";
                break;
            case "install-configure":
                value = 95;
                step.Text = "Konfigurowanie Magister Verbatim";
                detail.Text = "Windows tworzy skróty i reguły zapory.";
                break;
            case "cleanup":
                value = fraction ? 97 + (int)(2L * count / total) : 97;
                step.Text = "Usuwanie plików tymczasowych";
                detail.Text = "Instalator usuwa pobrane pakiety i pliki robocze. Dzienniki instalacji są dostępne do diagnozy.";
                break;
        }
        progress.Style = ProgressBarStyle.Continuous;
        progress.Value = Math.Max(progress.Value, Math.Min(99, value));
        percent.Text = "Przybliżony postęp —" + progress.Value + "%";
    }

    private static void OpenStartMenuShortcut(IWin32Window owner, string name)
    {
        string programs = Environment.GetFolderPath(Environment.SpecialFolder.CommonPrograms);
        string shortcut = Path.Combine(programs, ProductTitle, name + ".lnk");
        try
        {
            if (string.IsNullOrEmpty(programs) || !File.Exists(shortcut))
                throw new FileNotFoundException("Brakuje skrótu „" + name + "” w menu Start.");
            using (Process.Start(new ProcessStartInfo(shortcut) { UseShellExecute = true })) { }
        }
        catch (IOException error)
        {
            MessageBox.Show(owner, error.Message, ProductTitle, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
        catch (System.ComponentModel.Win32Exception error)
        {
            MessageBox.Show(owner, error.Message, ProductTitle, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }

    private static int RunWindow(string job, string cache)
    {
        return RunWindowCore(job, cache, () => FindInstalledProduct(UpgradeCode), OpenMaintenance);
    }

    private static void SizeSetupWindow(Form dialog, Rectangle workArea)
    {
        SizeF dpi = dialog.CurrentAutoScaleDimensions;
        float scaleX = dpi.Width / 96;
        float scaleY = dpi.Height / 96;
        int insetX = (int)Math.Round(12 * scaleX);
        int insetY = (int)Math.Round(12 * scaleY);
        int width = Math.Min((int)Math.Round(900 * scaleX), Math.Max(1, workArea.Width - 2 * insetX));
        int height = Math.Min((int)Math.Round(640 * scaleY), Math.Max(1, workArea.Height - 2 * insetY));

        dialog.MinimumSize = new Size(Math.Min(width, (int)Math.Round(520 * scaleX)),
            Math.Min(height, (int)Math.Round(400 * scaleY)));
        dialog.Bounds = new Rectangle(workArea.Left + (workArea.Width - width) / 2,
            workArea.Top + (workArea.Height - height) / 2, width, height);
    }

    private sealed class WordmarkLabel : Label
    {
        internal int HeightReduction { get; set; }

        public override Size GetPreferredSize(Size proposedSize)
        {
            Size size = base.GetPreferredSize(proposedSize);
            size.Height -= Math.Min(HeightReduction, Math.Max(0, size.Height - Font.Height + 2));
            return size;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            using (var outline = new GraphicsPath())
            using (var format = StringFormat.GenericTypographic)
            using (var ink = new SolidBrush(ForeColor))
            {
                float emSize = Font.SizeInPoints * e.Graphics.DpiY / 72;
                outline.AddString(Text, Font.FontFamily, (int)Font.Style, emSize, PointF.Empty, format);
                RectangleF bounds = outline.GetBounds();
                var state = e.Graphics.Save();
                // The visible left edge should match across fonts and sizes.
                e.Graphics.TranslateTransform(1 - bounds.Left, (ClientSize.Height - bounds.Height) / 2 - bounds.Top);
                e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
                e.Graphics.FillPath(ink, outline);
                e.Graphics.Restore(state);
            }
        }
    }

    private static void FitWidth(Control item, Control container)
    {
        Action resize = () => item.MaximumSize = new Size(Math.Max(1,
            container.ClientSize.Width - container.Padding.Horizontal - item.Margin.Horizontal), 0);
        container.ClientSizeChanged += (sender, args) => resize();
        resize();
    }

    private static void PrimaryButton(Button button)
    {
        if (SystemInformation.HighContrast) return;
        button.FlatStyle = FlatStyle.Flat;
        Action paint = () =>
        {
            button.BackColor = button.Enabled ? Color.FromArgb(23, 62, 90) : SystemColors.Control;
            button.ForeColor = button.Enabled ? Color.White : SystemColors.GrayText;
            button.FlatAppearance.BorderSize = button.Enabled ? 0 : 1;
            button.FlatAppearance.BorderColor = SystemColors.ControlDark;
        };
        button.EnabledChanged += (sender, args) => paint();
        paint();
    }

    private static string ValidateInstallDirectory(string value, string job, bool installed)
    {
        string path = value.Trim().Replace('/', '\\');
        if (path.Length < 3 || path[1] != ':' || path[2] != '\\')
            throw new ArgumentException("Podaj pełną ścieżkę do folderu na dysku, np. D:\\Programy\\Magister Verbatim.");

        string folder = Path.GetFullPath(path).TrimEnd('\\');
        if (folder.Length == 2 || File.Exists(folder))
            throw new ArgumentException("Wybierz folder przeznaczony na program.");
        if (!Directory.Exists(Path.GetPathRoot(folder)))
            throw new ArgumentException("Wybrany dysk jest niedostępny. Wybierz inny folder.");
        if (string.Equals(folder, job, StringComparison.OrdinalIgnoreCase) ||
            folder.StartsWith(job + "\\", StringComparison.OrdinalIgnoreCase))
            throw new ArgumentException("Wybierz folder poza katalogiem roboczym instalatora.");
        if (!installed && Directory.Exists(folder) && Directory.EnumerateFileSystemEntries(folder).Any())
            throw new ArgumentException("Przy pierwszej instalacji wybierz nowy lub pusty folder.");
        return folder;
    }

    private static void SizeInstallFolderDialog(Form dialog, Form owner, TableLayoutPanel layout, Rectangle workArea)
    {
        SizeF dpi = dialog.CurrentAutoScaleDimensions;
        int insetX = Math.Min((workArea.Width - 1) / 2, (int)Math.Round(12 * dpi.Width / 96));
        int insetY = Math.Min((workArea.Height - 1) / 2, (int)Math.Round(12 * dpi.Height / 96));
        Rectangle available = Rectangle.Inflate(workArea, -insetX, -insetY);
        Size frame = dialog.Size - dialog.ClientSize;
        int width = Math.Max(1, Math.Min((int)Math.Round(615 * dpi.Width / 96), available.Width - frame.Width));
        int heightLimit = Math.Max(1, available.Height - frame.Height);

        dialog.ClientSize = new Size(width, heightLimit);
        dialog.PerformLayout();
        dialog.ClientSize = new Size(width, Math.Min(layout.Height, heightLimit));
        int x = owner.Left + (owner.Width - dialog.Width) / 2;
        int y = owner.Top + (owner.Height - dialog.Height) / 2;
        dialog.Location = new Point(Math.Max(available.Left, Math.Min(x, available.Right - dialog.Width)),
            Math.Max(available.Top, Math.Min(y, available.Bottom - dialog.Height)));
    }

    private static string ConfirmInstallation(Form owner, string job, bool installed, out string computeMode)
    {
        using (var dialog = new Form())
        {
            dialog.SuspendLayout();
            dialog.Text = "Opcje instalacji";
            dialog.Font = owner.Font;
            dialog.AutoScaleDimensions = new SizeF(96, 96);
            dialog.AutoScaleMode = AutoScaleMode.Dpi;
            dialog.StartPosition = FormStartPosition.Manual;
            dialog.FormBorderStyle = FormBorderStyle.FixedDialog;
            dialog.ShowInTaskbar = dialog.MinimizeBox = dialog.MaximizeBox = false;
            dialog.AutoScroll = true;

            var layout = new TableLayoutPanel
            {
                Dock = DockStyle.Top, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink,
                Padding = new Padding(16), ColumnCount = 2, RowCount = 6
            };
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            for (int row = 0; row < layout.RowCount; row++)
                layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            dialog.Controls.Add(layout);

            var hint = new Label { AutoSize = true, Margin = new Padding(3, 0, 3, 10), Text = installed
                ? "Instalator użyje folderu zarejestrowanej instalacji Magister Verbatim."
                : "Zatwierdź domyślny folder programu albo wybierz inny." };
            layout.Controls.Add(hint, 0, 0);
            layout.SetColumnSpan(hint, 2);
            FitWidth(hint, layout);
            var path = new TextBox { Text = PreferredInstallDirectory(installed), Dock = DockStyle.Fill,
                AccessibleName = "Folder instalacji programu", ReadOnly = installed, TabIndex = 0 };
            layout.Controls.Add(path, 0, 1);
            var browse = new Button { Text = "Wybierz…", AutoSize = true, TabIndex = 1, Visible = !installed };
            layout.Controls.Add(browse, 1, 1);
            browse.Click += (sender, args) =>
            {
                using (var picker = new FolderBrowserDialog())
                {
                    picker.Description = "Wybierz folder instalacji Magister Verbatim.";
                    picker.SelectedPath = Directory.Exists(path.Text) ? path.Text : Path.GetDirectoryName(PreferredInstallDirectory(false));
                    if (picker.ShowDialog(dialog) == DialogResult.OK) path.Text = picker.SelectedPath;
                }
            };

            var modeLabel = new Label { Text = "Tryb obliczeń", AutoSize = true, Margin = new Padding(3, 12, 3, 3) };
            layout.Controls.Add(modeLabel, 0, 2);
            layout.SetColumnSpan(modeLabel, 2);
            var mode = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Dock = DockStyle.Fill,
                AccessibleName = "Tryb obliczeń", TabIndex = 2 };
            mode.Items.AddRange(new[] { "Automatycznie (CUDA lub CPU)", "Tylko CPU", "GPU (wymaga CUDA)" });
            layout.Controls.Add(mode, 0, 3);
            layout.SetColumnSpan(mode, 2);
            var modeHint = new Label { AutoSize = true, Margin = new Padding(3, 3, 3, 10) };
            layout.Controls.Add(modeHint, 0, 4);
            layout.SetColumnSpan(modeHint, 2);
            FitWidth(modeHint, layout);
            string[] modeHelp = {
                "Instalator spróbuje pobrać składniki CUDA. Jeśli pobranie się nie powiedzie, dokończy instalację w trybie CPU.",
                "Program będzie korzystać z procesora. Instalator pominie wszystkie paczki przeznaczone dla CUDA.",
                "Wybierz dla karty NVIDIA z obsługą CUDA. Błąd pobrania paczki CUDA przerwie instalację. Instalator pokaże szczegóły."
            };
            mode.SelectedIndexChanged += (sender, args) => modeHint.Text = modeHelp[mode.SelectedIndex];
            mode.SelectedIndex = 0;

            var buttons = new FlowLayoutPanel
            {
                Dock = DockStyle.Fill, AutoSize = true, FlowDirection = FlowDirection.RightToLeft,
                WrapContents = true, Padding = new Padding(0, 6, 0, 0), TabIndex = 3
            };
            var install = new Button { Text = "Rozpocznij instalację", AutoSize = true, MinimumSize = new Size(0, 34), TabIndex = 0 };
            var back = new Button { Text = "Wstecz", AutoSize = true, MinimumSize = new Size(92, 34), DialogResult = DialogResult.Cancel, TabIndex = 1 };
            PrimaryButton(install);
            buttons.Controls.Add(install);
            buttons.Controls.Add(back);
            layout.Controls.Add(buttons, 0, 5);
            layout.SetColumnSpan(buttons, 2);
            FitWidth(buttons, layout);
            dialog.AcceptButton = install;
            dialog.CancelButton = back;
            string selected = null;
            install.Click += (sender, args) =>
            {
                try
                {
                    selected = ValidateInstallDirectory(path.Text, job, installed);
                    dialog.DialogResult = DialogResult.OK;
                }
                catch (Exception error)
                {
                    MessageBox.Show(dialog, error.Message, "Sprawdź folder instalacji", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    path.Focus();
                }
            };
            dialog.Load += (sender, args) => SizeInstallFolderDialog(dialog, owner, layout, Screen.FromControl(owner).WorkingArea);
            dialog.ResumeLayout(false);
            bool confirmed = dialog.ShowDialog(owner) == DialogResult.OK;
            computeMode = new[] { "auto", "cpu", "gpu" }[mode.SelectedIndex];
            return confirmed ? selected : null;
        }
    }

    private static int RunWindowCore(string job, string cache, Func<string> detectInstalled, Func<string, int> removeInstalled)
    {
        return RunWindowWithActions(job, cache, detectInstalled, removeInstalled, InstallAndClean);
    }

    private static int RunWindowWithActions(string job, string cache, Func<string> detectInstalled, Func<string, int> removeInstalled,
        Func<string, string, IProgress<string>, string, string, InstallResult> install)
    {
        using (var dialog = new Form())
        using (var markStream = Assembly.GetExecutingAssembly().GetManifestResourceStream("MagisterVerbatim.Mark"))
        using (var mark = Image.FromStream(markStream))
        using (var windowIcon = Icon.ExtractAssociatedIcon(Application.ExecutablePath))
        using (var nameFont = new Font("Segoe UI Semibold", 14))
        using (var sloganFont = new Font("Segoe UI", 9))
        {
            int exitCode = 0;
            bool running = false;
            string installedProduct = detectInstalled();
            dialog.SuspendLayout();
            dialog.Text = ProductTitle + " " + ProductVersion + " — instalacja i odinstalowanie";
            dialog.Icon = windowIcon;
            dialog.Font = new Font("Segoe UI", 10);
            dialog.AutoScaleDimensions = new SizeF(96, 96);
            dialog.AutoScaleMode = AutoScaleMode.Dpi;
            dialog.ClientSize = new Size(884, 600);
            dialog.StartPosition = FormStartPosition.Manual;
            dialog.AutoScroll = true;
            bool highContrast = SystemInformation.HighContrast;
            Color backdrop = highContrast ? SystemColors.Window : Color.FromArgb(245, 244, 240);
            dialog.BackColor = backdrop;
            dialog.ForeColor = SystemColors.WindowText;
            // Fill normal windows and let the content scroll when a short work area cannot fit all rows.
            var layout = new TableLayoutPanel
            {
                Dock = DockStyle.Top, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink,
                Padding = new Padding(16), MinimumSize = new Size(0, dialog.ClientSize.Height),
                ColumnCount = 1, RowCount = 5
            };
            dialog.ClientSizeChanged += (sender, args) => layout.MinimumSize = new Size(0, dialog.ClientSize.Height);
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            dialog.Controls.Add(layout);
            var header = new TableLayoutPanel
            {
                ColumnCount = highContrast ? 1 : 2, RowCount = 1, AutoSize = true,
                Dock = DockStyle.Fill, Margin = new Padding(0, 0, 0, 8), AccessibleName = ProductTitle
            };
            if (!highContrast)
            {
                header.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
                header.Controls.Add(new PictureBox
                {
                    Image = mark, Anchor = AnchorStyles.Left, Size = new Size(36, 36),
                    SizeMode = PictureBoxSizeMode.Zoom, Margin = new Padding(0, 0, 4, 0)
                }, 0, 0);
            }
            header.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            var wordmark = new FlowLayoutPanel
            {
                AutoSize = true, Dock = DockStyle.Fill, Margin = new Padding(0),
                FlowDirection = FlowDirection.TopDown, WrapContents = false
            };
            wordmark.Controls.Add(new WordmarkLabel
            {
                Text = ProductTitle, AutoSize = true, Font = nameFont, Margin = new Padding(0), HeightReduction = 2,
                ForeColor = highContrast ? SystemColors.WindowText : Color.FromArgb(16, 43, 64)
            });
            wordmark.Controls.Add(new WordmarkLabel
            {
                Text = ProductSlogan, AutoSize = true, Font = sloganFont, Margin = new Padding(0),
                ForeColor = highContrast ? SystemColors.WindowText : Color.FromArgb(79, 96, 109)
            });
            header.Controls.Add(wordmark, highContrast ? 0 : 1, 0);
            layout.Controls.Add(header, 0, 0);
            var intro = new Label
            {
                Text = installedProduct == null
                     ? "Program wymaga 64-bitowego systemu Windows 10 lub 11 oraz procesora z obsługą AVX2. " +
                      "Do instalacji potrzebne są uprawnienia administratora. Zalecamy 16 GB pamięci RAM.\r\n" +
                      "Na czas instalacji zarezerwuj co najmniej 40 GB wolnego miejsca. Instalator pobierze około 4 GB danych. " +
                      "Po instalacji program zajmie kilka gigabajtów. Zostaw też miejsce na wybrane modele.\r\n" +
                      "Do instalacji i pobrania modeli potrzebujesz internetu. Po przygotowaniu modeli możesz transkrybować nagrania i redagować tekst offline. " +
                      "Przed instalacją zapoznaj się z warunkami w zakładkach poniżej."
                    : "Wykryto zainstalowaną wersję programu. Możesz pobrać i zainstalować tę wersję albo wybrać „Odinstaluj”. W oknie odinstalowania modele i projekty są domyślnie zachowywane, ale możesz wybrać ich usunięcie.",
                Dock = DockStyle.Fill, AutoSize = true, Margin = new Padding(0, 0, 0, 10)
            };
            layout.Controls.Add(intro, 0, 1);
            FitWidth(intro, layout);
            var documents = new TabControl
            {
                Dock = DockStyle.Fill, Margin = new Padding(0), MinimumSize = new Size(0, 144), Multiline = true,
                TabIndex = 0, AccessibleName = "Warunki i informacje o komponentach"
            };
            TableLayoutPanel installationStatus = null;
            AddDocument(documents, "Licencja (PL)", "MagisterVerbatim.License");
            AddDocument(documents, "License (EN)", "MagisterVerbatim.LicenseEnglish");
            var notices = AddDocument(documents, "Składniki i noty", "MagisterVerbatim.Notices");
            var saveLegal = new Button { Text = "Zapisz wykaz i teksty licencji…", Dock = DockStyle.Bottom, Height = 34 };
            saveLegal.Click += (sender, args) => SaveLegalFiles(dialog);
            notices.Controls.Add(saveLegal);
            AddDocument(documents, "Modele", "MagisterVerbatim.Models");
            layout.Controls.Add(documents, 0, 2);
            var accept = new CheckBox
            {
                Text = "Akceptuję warunki licencyjne " + ProductTitle + " i pobieranych komponentów",
                Dock = DockStyle.Fill, AutoSize = true, Margin = new Padding(0, 8, 0, 4), TabIndex = 1
            };
            layout.Controls.Add(accept, 0, 3);
            FitWidth(accept, layout);
            var buttons = new FlowLayoutPanel
            {
                Dock = DockStyle.Fill, FlowDirection = FlowDirection.RightToLeft,
                AutoSize = true, WrapContents = true, Padding = new Padding(0, 6, 0, 0), TabIndex = 2
            };
            var cancel = new Button { Text = "Anuluj", AutoSize = true, MinimumSize = new Size(104, 34) };
            var next = new Button { Text = "Pobierz i zainstaluj…", AutoSize = true, MinimumSize = new Size(158, 34), Enabled = false };
            var uninstall = new Button { Text = "Odinstaluj", AutoSize = true, MinimumSize = new Size(104, 34), Enabled = installedProduct != null };
            var run = new Button { Text = "Uruchom " + ProductTitle, AutoSize = true, MinimumSize = new Size(132, 34), Visible = false };
            var readme = new Button { Text = "Otwórz instrukcję", AutoSize = true, MinimumSize = new Size(132, 34), Visible = false };
            var showLogs = new Button { Text = "Otwórz dzienniki instalatora", AutoSize = true, MinimumSize = new Size(132, 34), Visible = false };
            PrimaryButton(next); PrimaryButton(run);
            buttons.Controls.Add(next);
            buttons.Controls.Add(cancel);
            buttons.Controls.Add(uninstall);
            buttons.Controls.Add(run);
            buttons.Controls.Add(readme);
            buttons.Controls.Add(showLogs);
            layout.Controls.Add(buttons, 0, 4);
            FitWidth(buttons, layout);
            dialog.AcceptButton = next;
            dialog.CancelButton = cancel;
            accept.CheckedChanged += (sender, args) => next.Enabled = accept.Checked && !running;
            cancel.Click += (sender, args) => dialog.Close();
            run.Click += (sender, args) => OpenStartMenuShortcut(dialog, ProductTitle);
            readme.Click += (sender, args) => OpenStartMenuShortcut(dialog, "README i instrukcja");
            showLogs.Click += (sender, args) =>
            {
                string logs = Path.Combine(Path.GetDirectoryName(job), "logs", "install-" + Path.GetFileName(job));
                string target = Directory.Exists(logs) ? logs : job;
                try { Process.Start(new ProcessStartInfo("explorer.exe", Quote(target)) { UseShellExecute = true }); }
                catch (System.ComponentModel.Win32Exception error) { MessageBox.Show(dialog, error.Message, ProductTitle); }
            };
            dialog.FormClosing += (sender, args) => args.Cancel = running;
            uninstall.Click += async (sender, args) =>
            {
                if (running) return;
                installedProduct = detectInstalled();
                if (installedProduct == null) { uninstall.Enabled = false; intro.Text = "Nie wykryto zainstalowanego Magister Verbatim."; return; }
                if (installationStatus != null) installationStatus.Dispose();
                running = true;
                uninstall.Enabled = next.Enabled = cancel.Enabled = accept.Enabled = false;
                documents.Hide(); accept.Hide(); next.Hide(); uninstall.Hide(); run.Hide(); readme.Hide();
                intro.Text = "Trwa odinstalowanie Magister Verbatim. Pozostaw to okno otwarte.";
                var removalStatus = new TableLayoutPanel { Dock=DockStyle.Fill, RowCount=4, ColumnCount=1, Padding=new Padding(8,16,8,0) };
                removalStatus.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
                removalStatus.RowStyles.Add(new RowStyle(SizeType.AutoSize));
                removalStatus.RowStyles.Add(new RowStyle(SizeType.AutoSize));
                removalStatus.RowStyles.Add(new RowStyle(SizeType.Absolute,24));
                removalStatus.RowStyles.Add(new RowStyle(SizeType.Percent,100));
                var removalStep = new Label { Text="Przygotowywanie odinstalowania", Dock=DockStyle.Fill, AutoSize=true, Margin=new Padding(0,0,0,16), Font=new Font(dialog.Font.FontFamily,dialog.Font.Size*1.6f,FontStyle.Bold) };
                var removalDetail = new Label { Text="W oknie wyboru zakresu potwierdź usunięcie programu. Modele i projekty są domyślnie zachowywane.", Dock=DockStyle.Fill, AutoSize=true, Margin=new Padding(0,0,0,24) };
                var removalBar = new ProgressBar { Dock=DockStyle.Fill, Style=ProgressBarStyle.Marquee };
                removalStatus.Controls.Add(removalStep,0,0); removalStatus.Controls.Add(removalDetail,0,1); removalStatus.Controls.Add(removalBar,0,2);
                FitWidth(removalStep,removalStatus); FitWidth(removalDetail,removalStatus);
                layout.Controls.Add(removalStatus,0,2); installationStatus=removalStatus;
                dialog.Refresh();
                string removalError = null;
                try { exitCode = await Task.Run(() => removeInstalled(installedProduct)); }
                catch (Exception error) { exitCode = 1; removalError = error.Message; }
                running = false;
                cancel.Enabled = true; cancel.Text="Zamknij"; dialog.AcceptButton=cancel;
                removalBar.Style=ProgressBarStyle.Continuous;
                installedProduct = detectInstalled();
                uninstall.Enabled = installedProduct != null;
                if (installedProduct == null)
                {
                    intro.Text=""; removalStep.Text="Magister Verbatim został odinstalowany";
                    removalDetail.Text="Zachowano dane, które wybrano w oknie odinstalowania."; removalBar.Value=100;
                    run.Enabled = readme.Enabled = false;
                }
                else
                {
                    intro.Text=""; removalBar.Value=0;
                    removalStep.Text=exitCode==1602 ? "Odinstalowanie anulowane" : "Odinstalowanie nie zostało ukończone";
                    removalDetail.Text=removalError ?? (exitCode==1602 ? "Magister Verbatim pozostaje zainstalowany." : "Kod Windows Installer: " + exitCode + ". Dzienniki są w katalogu MagisterVerbatimSetup\\logs w danych lokalnych użytkownika.");
                    uninstall.Show();
                }
                cancel.Focus();
            };
            next.Click += async (sender, args) =>
            {
                if (!accept.Checked || running) return;
                string computeMode;
                string installDirectory = ConfirmInstallation(dialog, job, detectInstalled() != null, out computeMode);
                if (installDirectory == null) return;
                running = true;
                uninstall.Enabled = false;
                uninstall.Hide();
                next.Hide();
                accept.Hide();
                cancel.Enabled = false;
                documents.Hide();
                intro.Text = "Trwa instalacja. Może potrwać wiele minut, a pasek postępu będzie przesuwał się skokowo. " +
                    "Możesz zminimalizować okno i wrócić po zakończeniu.";
                var status = new TableLayoutPanel { Dock = DockStyle.Fill, RowCount = 6, ColumnCount = 1, Padding = new Padding(8, 16, 8, 0) };
                status.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
                installationStatus = status;
                status.RowStyles.Add(new RowStyle(SizeType.AutoSize));
                status.RowStyles.Add(new RowStyle(SizeType.AutoSize));
                status.RowStyles.Add(new RowStyle(SizeType.Absolute, 24));
                status.RowStyles.Add(new RowStyle(SizeType.AutoSize));
                status.RowStyles.Add(new RowStyle(SizeType.AutoSize));
                status.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
                var step = new Label { Text = "Przygotowanie instalatora", Dock = DockStyle.Fill, AutoSize = true, Margin = new Padding(0,0,0,16), Font = new Font(dialog.Font.FontFamily, dialog.Font.Size*1.6f, FontStyle.Bold) };
                var detail = new Label { Dock = DockStyle.Fill, AutoSize = true, Margin = new Padding(0,0,0,24) };
                var bar = new ProgressBar { Dock = DockStyle.Fill, Style = ProgressBarStyle.Continuous, AccessibleName = "Postęp całej instalacji" };
                var percent = new Label { Dock = DockStyle.Fill, AutoSize = true, Margin = new Padding(0,8,0,0), Text = "Przybliżony postęp —0%", AccessibleName = "Łączny postęp instalacji" };
                var notice = new Label { Dock = DockStyle.Fill, AutoSize = true, Visible = false, Margin = new Padding(0,12,0,0) };
                status.Controls.Add(step, 0, 0);
                status.Controls.Add(detail, 0, 1);
                status.Controls.Add(bar, 0, 2);
                status.Controls.Add(percent, 0, 3);
                status.Controls.Add(notice, 0, 4);
                FitWidth(step, status); FitWidth(detail, status); FitWidth(percent, status); FitWidth(notice, status);
                layout.Controls.Add(status, 0, 2);
                bool cpuOnly = computeMode == "cpu";
                string downloadError = null;
                var progress = new Progress<string>(signal =>
                {
                    if (!running) return;
                    const string fallback = "cpu-fallback|";
                    const string failure = "download-error|";
                    if (signal.StartsWith(fallback, StringComparison.Ordinal))
                    {
                        cpuOnly = true;
                        notice.Text = "Przejście na CPU po błędzie pobierania CUDA. " + signal.Substring(fallback.Length);
                        notice.Show();
                    }
                    else if (signal.StartsWith(failure, StringComparison.Ordinal))
                        downloadError = signal.Substring(failure.Length);
                    else UpdateProgress(signal, step, detail, bar, percent);
                });
                string startError = null;
                InstallResult outcome = null;
                try { outcome = await Task.Run(() => install(job, cache, progress, installDirectory, computeMode)); exitCode = outcome.ExitCode; }
                catch (Exception error) { exitCode = 1; startError = error.Message; }
                running = false;
                installedProduct = detectInstalled();
                uninstall.Enabled = installedProduct != null;
                bar.Style = ProgressBarStyle.Continuous;
                if ((exitCode == 0 || exitCode == 3010) && outcome.CleanupWarning == null) bar.Value = 100;
                percent.Text = "Przybliżony postęp —" + bar.Value + "%";
                intro.Text = "";
                if (exitCode == 0 || exitCode == 3010)
                {
                    uninstall.Hide();
                    step.Text = cpuOnly ? "Magister Verbatim zainstalowany w trybie CPU" : "Magister Verbatim zainstalowany z obsługą CUDA";
                    if (notice.Visible) showLogs.Show();
                    detail.Text = exitCode == 3010 ? "Uruchom ponownie Windows, aby otworzyć Magister Verbatim."
                                                  : "Otwórz Magister Verbatim i przygotuj modele do transkrypcji.";
                    if (outcome.CleanupWarning != null)
                    {
                        step.Text = "Program zainstalowano. Pozostały pliki tymczasowe.";
                        step.Font = new Font(dialog.Font.FontFamily, dialog.Font.Size*1.3f, FontStyle.Bold);
                        detail.Text = outcome.CleanupWarning;
                        if (exitCode == 3010) detail.Text += " Uruchom ponownie Windows przed otwarciem Magister Verbatim.";
                        showLogs.Show();
                        SendMessageW(bar.Handle, 0x410, new IntPtr(3), IntPtr.Zero);
                    }
                    readme.Show();
                    readme.Enabled = true;
                    run.Enabled = exitCode == 0;
                    run.Show();
                }
                else if (exitCode == 1223 || exitCode == 1602)
                {
                    step.Text = "Instalacja anulowana";
                    detail.Text = (exitCode == 1223
                        ? "Anulowano potwierdzenie uprawnień administratora. "
                        : "Instalację anulowano w Windows Installer. ")
                        + "Uruchom instalator ponownie, aby wykorzystać zweryfikowane pobrania.";
                    showLogs.Show();
                    SendMessageW(bar.Handle, 0x410, new IntPtr(3), IntPtr.Zero);
                }
                else
                {
                    step.Text = "Instalacja przerwana";
                    detail.Text = startError ?? (downloadError != null
                        ? "Nie udało się pobrać lub zweryfikować wymaganego składnika. " + downloadError +
                            (computeMode == "gpu" ? " Uruchom instalator ponownie, aby spróbować z GPU lub wybrać CPU." : "")
                        : "Nie udało się zainstalować Magister Verbatim (kod " + exitCode + "). Otwórz dzienniki instalatora, a następnie uruchom instalator ponownie.");
                    showLogs.Show();
                    SendMessageW(bar.Handle, 0x410, new IntPtr(2), IntPtr.Zero);
                }
                cancel.Text = "Zamknij";
                cancel.Enabled = true;
                dialog.AcceptButton = cancel;
                cancel.Focus();
            };
            dialog.Load += (sender, args) => SizeSetupWindow(dialog, Screen.FromPoint(Cursor.Position).WorkingArea);
            dialog.ResumeLayout(false);

            // Hiding the window during asynchronous removal must not end the
            // application's message loop (ShowDialog returns when hidden).
            Application.Run(dialog);
            return exitCode;
        }
    }

    [STAThread]
    public static int Main(string[] args)
    {
        bool prepare = (args.Length == 3 || args.Length == 4) &&
            (args[0] == "--prepare-only" || args[0] == "--prepare-release");
        try
        {
            if (args.Length != 0 && !prepare) return 2;
            string computeMode = args.Length == 4 ? args[3] : "auto";
            if (computeMode != "auto" && computeMode != "cpu" && computeMode != "gpu") return 2;
            string local = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MagisterVerbatimSetup");
            using (var mutex = new Mutex(false, "Local\\MagisterVerbatimWindowsSetup"))
            {
                if (!mutex.WaitOne(0)) throw new InvalidOperationException("Trwa już przygotowanie Magister Verbatim.");
                try
                {
                    string job = prepare ? Path.GetFullPath(args[1]) : Path.Combine(local, Guid.NewGuid().ToString("N").Substring(0, 10));
                    string cache = prepare ? Path.GetFullPath(args[2]) : Path.Combine(local, "cache");
                    if (prepare)
                    {
                        bool isolated = args[0] == "--prepare-only";
                        return Prepare(job, cache, isolated, null, computeMode, releaseOnly: !isolated);
                    }
                    Application.EnableVisualStyles();
                    Application.SetCompatibleTextRenderingDefault(false);
                    return RunWindow(job, cache);
                }
                finally { mutex.ReleaseMutex(); }
            }
        }
        catch (Exception error)
        {
            if (prepare)
            {
                Console.Error.WriteLine(error);
                if (Directory.Exists(args[1]))
                {
                    try { File.WriteAllText(Path.Combine(args[1], "setup-error.log"), error.ToString()); }
                    catch (IOException) { }
                    catch (UnauthorizedAccessException) { }
                }
            }
            else MessageBox.Show(error.Message, ProductTitle, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
