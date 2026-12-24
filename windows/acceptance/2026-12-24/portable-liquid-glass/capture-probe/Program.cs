using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo;
using Pixel=System.Drawing.Point;
static class Probe {
 [DllImport("dwmapi.dll")] static extern int DwmFlush();
 [STAThread] static void Main(){
  PortableLiquidBackdropRecoveryChecks.Run((ok,name)=>{if(!ok)throw new Exception(name);Console.WriteLine(name);});
  var app=new Application{ShutdownMode=ShutdownMode.OnExplicitShutdown};
  var blue=Color.FromRgb(23,153,219);var amber=Color.FromRgb(238,166,62);
  Window Base(double x,Color c)=>new(){Left=x,Top=80,Width=90,Height=150,WindowStyle=WindowStyle.None,ResizeMode=ResizeMode.NoResize,ShowActivated=false,ShowInTaskbar=false,Topmost=true,Background=new SolidColorBrush(c)};
  var left=Base(60,blue);var right=Base(150,amber);
  var content=new Border{Background=new SolidColorBrush(Color.FromArgb(132,200,120,55))};
  var over=new Window{Left=80,Top=100,Width=120,Height=95,WindowStyle=WindowStyle.None,ResizeMode=ResizeMode.NoResize,AllowsTransparency=true,ShowActivated=false,ShowInTaskbar=false,Topmost=true,Background=Brushes.Transparent,Content=content};
  try {
   left.Show();right.Show();Flush();
   over.Show();Flush();
   int maxError=0,total=0;double sum=0;
   for(int k=0;k<12;k++){
    if(k==6){blue=Color.FromRgb(125,39,146);amber=Color.FromRgb(48,174,110);left.Background=new SolidColorBrush(blue);right.Background=new SolidColorBrush(amber);over.Left=90;}
    content.Background=new SolidColorBrush(Color.FromArgb((byte)(175+k*4),(byte)(210-k*8),(byte)(60+k*9),130)); Flush();
    var dpi=VisualTreeHelper.GetDpi(content);
    int w=(int)Math.Round(content.ActualWidth*dpi.DpiScaleX),h=(int)Math.Round(content.ActualHeight*dpi.DpiScaleY);
    var bitmap=new RenderTargetBitmap(w,h,dpi.PixelsPerInchX,dpi.PixelsPerInchY,PixelFormats.Pbgra32);bitmap.Render(content);
    var pixels=new byte[w*h*4];bitmap.CopyPixels(pixels,w*4,0);
    var local=new[]{new Point(12,20),new Point(33,50),new Point(92,20),new Point(105,50)};
    var screen=local.Select(p=>content.PointToScreen(p)).Select(p=>new Pixel((int)Math.Round(p.X),(int)Math.Round(p.Y))).ToArray();
    var observed=PortableBackdropSamples.ReadLiquid(screen);
    for(int i=0;i<local.Length;i++){
     var p=local[i];int at=((int)Math.Round(p.Y*dpi.DpiScaleY)*w+(int)Math.Round(p.X*dpi.DpiScaleX))*4;
     Color expected=i<2?blue:amber;
     if(!observed.TryGetValue(screen[i],out var shown)||!PortableLiquidBackdropRecovery.TryRecover(shown,pixels[at],pixels[at+1],pixels[at+2],pixels[at+3],out var recovered))throw new Exception("Actual synthetic capture unavailable");
     int e=Math.Max(Math.Abs(expected.R-recovered.R),Math.Max(Math.Abs(expected.G-recovered.G),Math.Abs(expected.B-recovered.B)));maxError=Math.Max(maxError,e);sum+=e;total++;
    }
   }
   Console.WriteLine($"actual WPF/GDI: {total} controlled points, max channel error {maxError}, mean {sum/total:F2}, two underlying windows changed and overlay moved");
   if(maxError>6)throw new Exception("Recovery exceeded tolerances");
  } finally{over.Close();right.Close();left.Close();app.Shutdown();}
 }
 static void Flush(){Dispatcher.CurrentDispatcher.Invoke(()=>{},DispatcherPriority.ApplicationIdle);DwmFlush();Thread.Sleep(85);DwmFlush();}
}
