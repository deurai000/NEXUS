using System;
using System.IO;
using System.IO.Compression;
using System.Windows.Forms;
using System.Reflection;
using System.Diagnostics;
using System.Threading;
using Microsoft.Win32;

[assembly: AssemblyProduct("NEXUS")]
class Setup {
    static readonly Assembly Self = Assembly.GetExecutingAssembly();
    static readonly string Version = Self.GetName().Version.ToString(3);
    static readonly string Local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    static string Target = Path.Combine(Local, "Programs", "NEXUS");
    static string Link = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "NEXUS.lnk");
    static string Key = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\NEXUS";
    static string Run = @"Software\Microsoft\Windows\CurrentVersion\Run";
    const string Helper = "Uninstall-NEXUS.exe";
    const string Proxy = @"data\caddy-duckdns.exe";
    static bool testing = false;
    static string In(string name) { return Path.Combine(Target, name); }
    static string Quote(string path) { return "\"" + path + "\""; }
    static bool Installed() {
        return File.Exists(In("python313._pth")) && File.Exists(In("desktop.py")) &&
               File.Exists(In("pythonw.exe")) && File.Exists(In(@"controllers\version.py"));
    }
    static void CheckFolder(string path) {
        if ((File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
            throw new IOException("Cannot service a linked directory. " + path);
    }
    static void CheckStopped() {
        if (testing) return;
        EventWaitHandle handle;
        if (EventWaitHandle.TryOpenExisting(@"Local\NEXUS.Controller.Show", out handle)) {
            handle.Dispose();
            throw new IOException("Choose Quit NEXUS from the system tray, then try again.");
        }
    }
    static void Register() {
        Directory.CreateDirectory(Path.GetDirectoryName(Link));
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic shortcut = shell.CreateShortcut(Link);
        shortcut.TargetPath = In("pythonw.exe");
        shortcut.Arguments = Quote(In("desktop.py"));
        shortcut.WorkingDirectory = Target;
        shortcut.Save();
        using (var key = Registry.CurrentUser.CreateSubKey(Key)) {
            key.SetValue("DisplayName", "NEXUS");
            key.SetValue("DisplayVersion", Version);
            key.SetValue("InstallLocation", Target);
            key.SetValue("UninstallString", Quote(In(Helper)));
            key.SetValue("NoModify", 1);
            key.SetValue("NoRepair", 1);
        }
    }
    static void Unregister() {
        using (var run = Registry.CurrentUser.OpenSubKey(Run, true)) {
            string expected = In("pythonw.exe") + " " + In("desktop.py") + " --startup";
            if (run != null && String.Equals(Convert.ToString(run.GetValue("NEXUS")).Replace("\"", ""),
                                             expected, StringComparison.OrdinalIgnoreCase))
                run.DeleteValue("NEXUS", false);
        }
        if (File.Exists(Link)) {
            dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            dynamic shortcut = shell.CreateShortcut(Link);
            if (String.Equals((string)shortcut.TargetPath, In("pythonw.exe"), StringComparison.OrdinalIgnoreCase))
                File.Delete(Link);
        }
        using (var key = Registry.CurrentUser.OpenSubKey(Key)) {
            if (key == null || (string)key.GetValue("InstallLocation") != Target) return;
        }
        Registry.CurrentUser.DeleteSubKey(Key, false);
    }

    // Never remove files outside the packaged list. Leave extra files in the backup.
    static void CleanOld(string old) {
        using (var reader = new StreamReader(Self.GetManifestResourceStream("files"))) {
            string name;
            while ((name = reader.ReadLine()) != null) {
                string file = Path.Combine(old, name);
                string dir = Path.GetDirectoryName(file);
                if (!File.Exists(file)) continue;
                for (string p = dir; p != old; p = Path.GetDirectoryName(p)) CheckFolder(p);
                File.Delete(file);
                while (dir != old && !System.Linq.Enumerable.Any(Directory.EnumerateFileSystemEntries(dir))) {
                    Directory.Delete(dir);
                    dir = Path.GetDirectoryName(dir);
                }
            }
        }
        if (Directory.GetFileSystemEntries(old).Length == 0) Directory.Delete(old);
    }

    static void Change(bool remove) {
        CheckStopped();
        bool exists = Directory.Exists(Target);
        if (exists) {
            CheckFolder(Target);
            if (!Installed() && (remove || !File.Exists(In(".nexus-retained"))))
                throw new IOException("Unrecognized installation folder. No changes made.");
            if (Directory.Exists(In("data"))) CheckFolder(In("data"));
        } else if (remove) throw new IOException("NEXUS is not installed.");
        string stage = Target + ".stage-" + Guid.NewGuid();
        string old = Target + ".previous-" + Guid.NewGuid();
        Directory.CreateDirectory(stage);
        bool prior = false, movedData = false, deployed = false, committed = false;
        string nextData = Path.Combine(stage, "data");
        string oldData = Path.Combine(old, "data");
        string savedProxy = Path.Combine(old, "previous-caddy.exe");
        string freshProxy = Path.Combine(stage, "new-caddy.exe");
        bool proxyMoved = false, proxyAdded = false;
        try {
            if (!remove) {
                using (var stream = Self.GetManifestResourceStream("payload"))
                using (var archive = new ZipArchive(stream)) archive.ExtractToDirectory(stage);
                Probe(stage, "import desktop,app,start_nexus,controllers.gpu");
                File.Move(Path.Combine(stage, Proxy), freshProxy);
                // Discard only the probe's disposable database and session key.
                Directory.Delete(nextData, true);
            } else File.WriteAllText(Path.Combine(stage, ".nexus-retained"), Version);
            CheckStopped();
            if (exists) {
                Directory.Move(Target, old);
                prior = true;
                if (Directory.Exists(oldData)) {
                    Directory.Move(oldData, nextData);
                    movedData = true;
                    if (File.Exists(Path.Combine(stage, Proxy))) {
                        File.Move(Path.Combine(stage, Proxy), savedProxy);
                        proxyMoved = true;
                    }
                }
            }
            Directory.CreateDirectory(nextData);
            if (!remove) {
                File.Move(freshProxy, Path.Combine(stage, Proxy));
                proxyAdded = true;
            }
            Directory.Move(stage, Target);
            deployed = true;
            if (remove) Unregister(); else Register();
            committed = true;
        } catch {
            if (deployed) Directory.Move(Target, stage);
            if (proxyAdded) File.Delete(Path.Combine(stage, Proxy));
            if (proxyMoved) File.Move(savedProxy, Path.Combine(stage, Proxy));
            if (movedData) Directory.Move(nextData, oldData);
            if (prior) Directory.Move(old, Target);
            if (deployed && !Installed()) Unregister();
            throw;
        } finally {
            if (!committed && Directory.Exists(stage) && (!movedData || !Directory.Exists(nextData)))
                Directory.Delete(stage, true);
        }
        if (prior) {
            try {
                if (proxyMoved) File.Delete(savedProxy);
                CleanOld(old);
            } catch (IOException) {} catch (UnauthorizedAccessException) {}
            if (!testing && Directory.Exists(old))
                MessageBox.Show("Extra files were preserved in " + old, "NEXUS");
        }
    }
    static void Probe(string folder, string code) {
        var info = new ProcessStartInfo(Path.Combine(folder, "python.exe"), "-B -c " + Quote(code));
        info.WorkingDirectory = folder;
        info.UseShellExecute = false;
        info.CreateNoWindow = true;
        using (var child = Process.Start(info)) {
            child.WaitForExit();
            if (child.ExitCode != 0) throw new IOException("NEXUS runtime check failed.");
        }
    }

    static void Require(bool ok) {
        if (!ok) throw new IOException("Installer lifecycle check failed.");
    }
    static void Verify() {
        string id = "NexusCheck-" + Guid.NewGuid();
        string root = Path.Combine(Path.GetTempPath(), id);
        Target = Path.Combine(root, "NEXUS Test");
        Link = Path.Combine(root, "NEXUS.lnk");
        Key = @"Software\" + id;
        Run = Key + "Run";
        Directory.CreateDirectory(Target);
        try {
            bool blocked = false;
            try { Change(false); } catch (IOException) { blocked = true; }
            Require(blocked);
            Directory.Delete(Target);
            Change(false);
            Require(Installed() && File.Exists(Link) && File.Exists(In(Helper)));
            using (var key = Registry.CurrentUser.OpenSubKey(Key))
                Require((string)key.GetValue("UninstallString") == Quote(In(Helper)));
            Probe(Target, "from controllers import auth,preferences;auth.initialize_database();"
                + "open('data/test.token','w').write(auth.authorize_device('Test phone'));"
                + "preferences.save(dict(preferences.defaults(),theme='Light'))");
            string check = "from controllers import auth,preferences;"
                + "assert auth.validate_device(open('data/test.token').read())['name']=='Test phone';"
                + "assert preferences.load()['theme']=='Light'";
            Directory.CreateDirectory(In(@"data\Transfer\Inbox"));
            File.WriteAllText(In(@"data\Transfer\Inbox\sample.txt"), "sample");
            File.WriteAllText(In("desktop.py"), "# old version");
            File.Delete(In(Helper));
            using (var run = Registry.CurrentUser.CreateSubKey(Run))
                run.SetValue("NEXUS", Quote(In("pythonw.exe")) + " " + Quote(In("desktop.py")) + " --startup");
            Change(false);
            Require(File.Exists(In(Helper)) && File.ReadAllText(In("desktop.py")) != "# old version");
            Probe(Target, check);
            Change(true);
            Require(!File.Exists(Link) && !Installed() && !File.Exists(In(Helper)) && !File.Exists(In(Proxy)));
            Require(Registry.CurrentUser.OpenSubKey(Key) == null);
            using (var run = Registry.CurrentUser.OpenSubKey(Run)) Require(run.GetValue("NEXUS") == null);
            Require(File.ReadAllText(In(@"data\Transfer\Inbox\sample.txt")) == "sample");
            Change(false);
            Probe(Target, check);
            Change(true);
        } finally {
            Registry.CurrentUser.DeleteSubKey(Key, false);
            Registry.CurrentUser.DeleteSubKey(Run, false);
            Directory.Delete(root, true);
        }
    }

    [STAThread]
    static int Main(string[] args) {
        try {
#if UNINSTALL
            if (String.Equals(Self.Location, In(Helper), StringComparison.OrdinalIgnoreCase)) {
                CheckStopped();
                string copy = Path.Combine(Path.GetTempPath(), "NexusRemove-" + Guid.NewGuid() + ".exe");
                File.Copy(Self.Location, copy);
                var info = new ProcessStartInfo(copy, "--remove " + Process.GetCurrentProcess().Id);
                info.WorkingDirectory = Path.GetTempPath();
                Process.Start(info);
                return 0;
            }
            if (args.Length != 2 || args[0] != "--remove") return 1;
            try {
                using (var parent = Process.GetProcessById(int.Parse(args[1])))
                    if (!parent.WaitForExit(10000)) throw new IOException("Uninstaller is still running.");
            } catch (ArgumentException) {}
            if (MessageBox.Show("Remove NEXUS and its shortcuts? Settings, authorizations and transfers stay in\n" + In("data") + "\nA reinstall will reuse them.",
                "NEXUS", MessageBoxButtons.OKCancel) != DialogResult.OK) return 0;
            bool remove = true;
#else
            testing = args.Length == 1 && args[0] == "--verify";
            if (testing) { Verify(); return 0; }
            string verb = Installed() ? "Update or repair" : "Install";
            if (MessageBox.Show(verb + " NEXUS " + Version + " for this account?\n" + Target +
                "\n\nExisting preferences, paired devices and files in data will be reused. " +
                "Quit NEXUS before continuing.", "NEXUS Setup", MessageBoxButtons.OKCancel) != DialogResult.OK) return 0;
            bool remove = false;
#endif
            bool created;
            using (var mutex = new Mutex(true, @"Local\NEXUS.Setup", out created)) {
                if (!created) throw new IOException("Another setup is running.");
                Change(remove);
            }
            MessageBox.Show(remove ? "Removed NEXUS. Your data remains in " + In("data") :
                "Installed NEXUS " + Version + ". Open it from Start.", "NEXUS Setup");
            return 0;
        } catch (Exception e) {
            if (!testing) MessageBox.Show(e.Message, "NEXUS Setup");
            else Console.Error.WriteLine(e);
            return 1;
        }
    }
}
