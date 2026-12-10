using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

// Only the workspace created by this invocation may be removed. Failed builds
// and --prepare-only outputs are deliberately retained for diagnosis/reuse.
internal sealed class InstallationWorkspace
{
    private readonly string home, job, cache, token;
    internal readonly string Logs;
    private const string Marker = ".magister_verbatim-install-work";
    private static readonly Regex JobId = new Regex("^[a-f0-9]{10}$");

    internal InstallationWorkspace(string home, string job, string cache)
    {
        this.home = Path.GetFullPath(home).TrimEnd(Path.DirectorySeparatorChar);
        this.job = Path.GetFullPath(job).TrimEnd(Path.DirectorySeparatorChar);
        this.cache = Path.GetFullPath(cache).TrimEnd(Path.DirectorySeparatorChar);
        if (this.home.Length < 3 || this.home[1] != ':' || this.home[2] != '\\' ||
            !Same(Path.GetDirectoryName(this.job), this.home) ||
            !Same(this.cache, Path.Combine(this.home, "cache")) ||
            !JobId.IsMatch(Path.GetFileName(this.job)))
            throw new IOException("Nieprawidłowy katalog roboczy instalatora.");
        token = Guid.NewGuid().ToString("N");
        WithWorkspaceLock(() =>
        {
            CheckAncestors(this.home);
            if (CheckEntry(this.job).HasValue)
                throw new IOException("Katalog roboczy instalatora już istnieje.");
            Directory.CreateDirectory(this.job);
            File.WriteAllText(Path.Combine(this.job, Marker), token, Encoding.ASCII);
        });
        Logs = Path.Combine(this.home, "logs", "install-" + Path.GetFileName(this.job));
    }

    private void WithWorkspaceLock(Action action)
    {
        string key;
        using (SHA256 hash = SHA256.Create())
            key = BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(home.ToUpperInvariant())));
        using (var gate = new Mutex(false, @"Global\MagisterVerbatimSetup-" + key))
        {
            try { gate.WaitOne(); }
            catch (AbandonedMutexException) { }
            try { action(); }
            finally { gate.ReleaseMutex(); }
        }
    }

    private static bool Same(string a, string b)
    {
        return string.Equals(a, b, StringComparison.OrdinalIgnoreCase);
    }

    private static void CheckAncestors(string path)
    {
        if (path.Length > 3) CheckAncestors(path.Substring(0, Math.Max(3, path.LastIndexOf('\\'))));
        CheckEntry(path);
    }

    private static FileAttributes? CheckEntry(string path)
    {
        uint attributes = GetFileAttributesW(NativePath(path));
        if (attributes == uint.MaxValue)
        {
            int error = Marshal.GetLastWin32Error();
            if (error == 2 || error == 3) return null;
            throw FileError(path, error);
        }
        var flags = (FileAttributes)attributes;
        if ((flags & FileAttributes.ReparsePoint) != 0)
            throw new IOException("Nie można posprzątać dowiązania: " + path);
        return flags;
    }

    private static string NativePath(string path)
    {
        // Only normalized local paths rooted at the verified workspace are used.
        // Win32 requires the extended prefix to bypass legacy MAX_PATH handling.
        return @"\\?\" + path;
    }

    private static IOException FileError(string path, int error)
    {
        var cause = new Win32Exception(error);
        return new IOException(path + ": " + cause.Message, cause);
    }

    private static IEnumerable<string> Names(string directory)
    {
        FindData entry;
        IntPtr handle = FindFirstFileW(NativePath(directory + "\\*"), out entry);
        if (handle == new IntPtr(-1))
        {
            int error = Marshal.GetLastWin32Error();
            if (error == 2) yield break;
            throw FileError(directory, error);
        }
        try
        {
            do
            {
                if (entry.Name != "." && entry.Name != "..") yield return entry.Name;
            } while (FindNextFileW(handle, out entry));
            int error = Marshal.GetLastWin32Error();
            if (error != 18) throw FileError(directory, error);
        }
        finally { FindClose(handle); }
    }

    private static void Collect(string directory, List<string> files, List<string> directories)
    {
        CheckAncestors(directory);
        foreach (string name in Names(directory))
        {
            string child = directory + "\\" + name;
            var attributes = CheckEntry(child);
            if (!attributes.HasValue) continue;
            if ((attributes.Value & FileAttributes.Directory) != 0) Collect(child, files, directories);
            else files.Add(child);
        }
        directories.Add(directory);
    }

    private static void Remove(string path, bool directory)
    {
        CheckAncestors(path);
        bool removed = directory ? RemoveDirectoryW(NativePath(path)) : DeleteFileW(NativePath(path));
        if (removed) return;
        int error = Marshal.GetLastWin32Error();
        if (error != 2 && error != 3) throw FileError(path, error);
    }

    private bool OtherJobNeedsCache()
    {
        foreach (string name in Names(home))
        {
            if (!JobId.IsMatch(name)) continue;
            string sibling = Path.Combine(home, name);
            if (Same(sibling, job)) continue;
            var attributes = GetFileAttributesW(NativePath(sibling));
            if (attributes == uint.MaxValue || (attributes & (uint)FileAttributes.ReparsePoint) != 0)
                return true;
            if ((attributes & (uint)FileAttributes.Directory) != 0 &&
                GetFileAttributesW(NativePath(Path.Combine(sibling, Marker))) != uint.MaxValue)
                return true;
        }
        return false;
    }

    internal void Cleanup(IProgress<string> progress)
    {
        string marker = Path.Combine(job, Marker);
        CheckAncestors(marker);
        if (File.ReadAllText(marker, Encoding.ASCII) != token)
            throw new IOException("Nie można potwierdzić właściciela plików roboczych.");
        var files = new List<string>();
        var directories = new List<string>();
        Collect(job, files, directories);
        var cacheFiles = new List<string>();
        bool keepSharedCache = OtherJobNeedsCache();
        if (!keepSharedCache && CheckEntry(cache).HasValue)
        {
            CheckAncestors(cache);
            using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("MagisterVerbatim.CacheFiles"))
            using (var reader = new StreamReader(stream, Encoding.UTF8))
            {
                string name;
                while ((name = reader.ReadLine()) != null)
                {
                    if (string.IsNullOrWhiteSpace(name)) continue;
                    if (Path.GetFileName(name) != name) throw new IOException("Nieprawidłowa lista cache.");
                    foreach (string suffix in new[] { "", ".partial", ".pending" })
                    {
                        string file = Path.Combine(cache, name + suffix);
                        var attributes = CheckEntry(file);
                        if (attributes.HasValue && (attributes.Value & FileAttributes.Directory) == 0)
                            cacheFiles.Add(file);
                    }
                }
            }
        }
        CheckAncestors(Logs);
        Directory.CreateDirectory(Logs);
        foreach (string name in new[] { "setup.log", "prepare.log", "msi.log" })
        {
            string source = Path.Combine(job, name);
            string target = Path.Combine(Logs, name);
            CheckAncestors(source);
            CheckAncestors(target);
            if (CheckEntry(source).HasValue && !CopyFileW(NativePath(source), NativePath(target), false))
                throw FileError(target, Marshal.GetLastWin32Error());
        }
        // Keep the ownership marker until the very end, so a partial cleanup
        // remains identifiable. Do not touch other jobs or unknown cache files.
        files.RemoveAll(file => Same(file, marker));
        int completed = 0, total = files.Count + directories.Count + cacheFiles.Count + 1;
        foreach (string file in files)
        {
            Remove(file, false);
            completed++;
            if (progress != null && completed % 200 == 0) progress.Report("cleanup|" + completed + "|" + total);
        }
        foreach (string directory in directories)
        {
            if (Same(directory, job)) continue;
            Remove(directory, true);
            completed++;
        }
        // Recheck just before touching the shared cache. Leave its directory in
        // place during other work and preserve every name outside the catalog.
        WithWorkspaceLock(() =>
        {
            keepSharedCache = keepSharedCache || OtherJobNeedsCache();
            if (keepSharedCache) return;
            foreach (string file in cacheFiles) Remove(file, false);
            if (CheckEntry(cache).HasValue)
            {
                using (var entries = Names(cache).GetEnumerator())
                    if (!entries.MoveNext()) Remove(cache, true);
            }
        });
        CheckAncestors(marker);
        if (File.ReadAllText(marker, Encoding.ASCII) != token)
            throw new IOException("Nie można potwierdzić właściciela plików roboczych.");
        foreach (string name in Names(job))
            if (!Same(name, Marker)) throw new IOException("Katalog roboczy zmienił się podczas sprzątania: " + job);
        string receipt = Path.Combine(Logs, "cleanup.txt");
        CheckAncestors(receipt);
        Remove(marker, false);
        try { Remove(job, true); }
        catch (IOException)
        {
            CheckAncestors(marker);
            using (var stream = new FileStream(marker, FileMode.CreateNew))
            using (var writer = new StreamWriter(stream, Encoding.ASCII)) writer.Write(token);
            throw;
        }
        File.WriteAllText(receipt, keepSharedCache ?
            "Usunięto pliki robocze. Zachowano wspólny cache dla innej instalacji.\r\n" :
            "Usunięto pliki robocze instalacji i pobrane zależności.\r\n", Encoding.UTF8);
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct FindData
    {
        internal uint Attributes;
        internal System.Runtime.InteropServices.ComTypes.FILETIME Creation, Access, Change;
        internal uint SizeHigh, SizeLow, Reserved0, Reserved1;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)] internal string Name;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 14)] internal string AlternateName;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern uint GetFileAttributesW(string path);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern IntPtr FindFirstFileW(string pattern, out FindData data);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool FindNextFileW(IntPtr handle, out FindData data);
    [DllImport("kernel32.dll", ExactSpelling = true)] private static extern bool FindClose(IntPtr handle);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool DeleteFileW(string path);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool RemoveDirectoryW(string path);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern bool CopyFileW(string source, string target, bool failIfExists);
}
