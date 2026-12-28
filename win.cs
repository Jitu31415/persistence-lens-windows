using System; using System.IO; using System.Drawing; using System.Windows.Forms;
static class P { [STAThread] static void Main(string[] a) {
  var f = new Form(); f.Text = a[0]; f.Size = new Size(int.Parse(a[1]), int.Parse(a[2])); f.StartPosition = FormStartPosition.CenterScreen; f.TopMost = true; f.BackColor = Color.White;
  var l = new Label(); l.Dock = DockStyle.Fill; l.Font = new Font("Arial", 30); l.Text = File.ReadAllText("text.txt"); if (l.Text.StartsWith("image:")) { l.Text=""; var p = new PictureBox(); p.Dock = DockStyle.Fill; p.SizeMode = PictureBoxSizeMode.Zoom; p.Image = Image.FromFile(File.ReadAllText("text.txt").Substring(6).Trim()); f.Controls.Add(p); } else f.Controls.Add(l);
  f.Shown += delegate { f.Activate(); }; Application.Run(f); } }
