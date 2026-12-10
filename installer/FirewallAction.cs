using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;

// Windows Installer loads this helper from its Binary table. The application
// directory supplies rule targets and is never used to locate executable code.
internal static class FirewallAction
{
    private static int Main(string[] args)
    {
        try
        {
            if ((args.Length != 2 && (args.Length != 3 || args[2] != "cpu")) ||
                (args[0] != "add" && args[0] != "remove" && args[0] != "restore"))
                throw new ArgumentException("Invalid firewall action.");
            string path = args[1];
            if (path.Length < 4 || path[1] != ':' || path[2] != '\\' || path.IndexOf(':', 2) >= 0)
                throw new ArgumentException("A local application path is required.");
            path = Path.GetFullPath(path);

            string script;
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("MagisterVerbatim.FirewallScript"))
            using (var reader = new StreamReader(stream, Encoding.UTF8))
                script = reader.ReadToEnd();
            string command = "& {\r\n" + script + "\r\n} -InstallRoot $env:MAGISTER_VERBATIM_FIREWALL_ROOT";
            if (args[0] == "remove") command += " -Remove";
            if (args[0] == "restore") command += " -Restore";
            if (args.Length == 3) command += " -CpuOnly";
            string shell = Path.Combine(Environment.SystemDirectory, "WindowsPowerShell", "v1.0", "powershell.exe");
            string encoded = Convert.ToBase64String(Encoding.Unicode.GetBytes(command));
            var start = new ProcessStartInfo(shell, "-NoProfile -NonInteractive -EncodedCommand " + encoded)
            {
                UseShellExecute = false,
                CreateNoWindow = true,
                WorkingDirectory = Environment.SystemDirectory
            };
            start.EnvironmentVariables["PSModulePath"] = Path.Combine(Path.GetDirectoryName(shell), "Modules");
            start.EnvironmentVariables["MAGISTER_VERBATIM_FIREWALL_ROOT"] = path;
            using (var process = Process.Start(start))
            {
                process.WaitForExit();
                return process.ExitCode;
            }
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.Message);
            return 1;
        }
    }
}
