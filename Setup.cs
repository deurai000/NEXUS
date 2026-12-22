using System;
using System.IO;
using System.IO.Compression;
using System.Windows.Forms;
using System.Reflection;
using System.Diagnostics;
[assembly: AssemblyProduct("NEXUS")]
class Setup {
    [STAThread]
    static int Main(string[] args) {
        bool test = args.Length == 1 && args[0] == "--verify";
        string version = Assembly.GetExecutingAssembly().GetName().Version.ToString(3);
        string root = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string target = test ? Path.Combine(Path.GetTempPath(), "NexusCheck-" + Guid.NewGuid()) :
                              Path.Combine(root, "Programs", "NEXUS");
        string stage = target + "-" + Guid.NewGuid();
        try {
            if (!test && MessageBox.Show("Install NEXUS " + version + " for this account?\n" + target +
                "\n\nCreates a Start menu shortcut. Startup is optional.", "NEXUS Setup",
                MessageBoxButtons.OKCancel) != DialogResult.OK) return 0;
            if (Directory.Exists(target)) throw new IOException("NEXUS is already installed. Existing files were left intact.");
            Directory.CreateDirectory(stage);
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload"))
            using (var archive = new ZipArchive(stream)) archive.ExtractToDirectory(stage);
            string check = " -B -c \"import desktop,app,start_nexus,controllers.gpu;print('OK')\"";
            var probe = new ProcessStartInfo(Path.Combine(stage,"python.exe"), check);
            probe.WorkingDirectory = stage;
            probe.UseShellExecute = false;
            probe.CreateNoWindow = true;
            using (var child = Process.Start(probe)) {
                child.WaitForExit();
                if (child.ExitCode != 0) throw new Exception("Runtime check failed.");
            }
            if (test) return 0;
            Directory.Move(stage, target);
            string programs = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
            dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
            dynamic shortcut = shell.CreateShortcut(Path.Combine(programs,"NEXUS.lnk"));
            shortcut.TargetPath = Path.Combine(target,"pythonw.exe");
            shortcut.Arguments = "\""+ Path.Combine(target,"desktop.py") +"\"";
            shortcut.WorkingDirectory = target;
            shortcut.Save();
            MessageBox.Show("Installed. Open NEXUS from Start and configure DuckDNS before starting the server.", "NEXUS Setup");
            return 0;
        } catch (Exception e) {
            if (!test) MessageBox.Show(e.Message,"NEXUS Setup");
            return 1;
        } finally {
            if (Directory.Exists(stage)) Directory.Delete(stage,true);
        }
    }
}
