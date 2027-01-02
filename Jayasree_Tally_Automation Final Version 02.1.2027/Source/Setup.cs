using System;
using System.Windows.Forms;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
[assembly: AssemblyTitle("Jayasree Tally Automation Setup")]
[assembly: AssemblyProduct("Jayasree Tally Automation")]
[assembly: AssemblyVersion("6.0.0.0")]
[assembly: AssemblyFileVersion("6.0.0.0")]
class Setup {
 [STAThread] static int Main(string[] args){
 bool test=args.Length==1&&args[0]=="--selftest";
 try{
 if(!test && MessageBox.Show("Install Jayasree Tally Automation for your Windows account? Your Tally data will not be changed.","Jayasree | Offline edition",MessageBoxButtons.YesNo)!=DialogResult.Yes)return 0;
 var root=test?Path.GetFullPath("Trial"):Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"JayasreeAutomation");
 var dir=Path.Combine(root,"App-"+Guid.NewGuid().ToString("N").Substring(0,8));Directory.CreateDirectory(dir);
 using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("payload"))
 using(var zip=new ZipArchive(stream,ZipArchiveMode.Read))zip.ExtractToDirectory(dir);
 var exe=Path.Combine(dir,"Jayasree.exe");
 if(!File.Exists(exe))throw new Exception("Application is missing");
 if(test){
 var p=Process.Start(new ProcessStartInfo(exe,"--selftest"){UseShellExecute=false,CreateNoWindow=true});p.WaitForExit();return p.ExitCode;
 }
 var menu=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs),"Jayasree Tally Automation.lnk");
 dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
 dynamic link=shell.CreateShortcut(menu);link.TargetPath=exe;link.WorkingDirectory=dir;link.Save();
 if(MessageBox.Show("Create a desktop shortcut as well?","Jayasree 6.0",MessageBoxButtons.YesNo)==DialogResult.Yes){
 var desktop=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"Jayasree Tally Automation.lnk");
 if(!File.Exists(desktop))File.Copy(menu,desktop);else MessageBox.Show("A desktop shortcut already exists. Use Start to open version 6.0.");
 }
 MessageBox.Show("Installed. Open Jayasree Tally Automation from Start or the desktop shortcut. Use the shortcut for daily work.","Jayasree 6.0");
 return 0;
 }catch(Exception e){if(test)File.WriteAllText("InstallError.txt",e.ToString());else MessageBox.Show(e.Message,"Installation failed");return 1;}
 }
}
