using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using Path=System.IO.Path;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Shapes;
using System.Windows.Threading;
using AwesomeInterview.NativeDemo;
using AwesomeInterview.NativeDemo.Data;
using D=System.Drawing;
using W=System.Windows;
using Color=System.Windows.Media.Color;
using Brush=System.Windows.Media.Brush;
using Brushes=System.Windows.Media.Brushes;
using FontFamily=System.Windows.Media.FontFamily;

static class LiveAcceptance
{
    const BindingFlags All=BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic;
    const BindingFlags Static=BindingFlags.Static|BindingFlags.Public|BindingFlags.NonPublic;
    static object? Get(object x,string field)=>x.GetType().GetField(field,All)!.GetValue(x);
    static void Set(object x,string field,object? value)=>x.GetType().GetField(field,All)!.SetValue(x,value);
    static object? Call(object x,string method,params object?[] args)=>x.GetType().GetMethod(method,All)!.Invoke(x,args);
    [DllImport("dwmapi.dll")] static extern int DwmFlush();
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h,IntPtr after,int x,int y,int width,int height,uint flags);
    [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr hwnd,int index);
    [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(POINT point);
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr hwnd,uint flags);
    [StructLayout(LayoutKind.Sequential)] struct POINT { public int X,Y; }
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr hwnd,out RECT rect);
    [StructLayout(LayoutKind.Sequential)] struct RECT { public int Left,Top,Right,Bottom; }
    static void Place(Window w,int x,int y,int width,int height)
    {
        if(!SetWindowPos(new WindowInteropHelper(w).Handle,new IntPtr(-1),x,y,width,height,0x10))throw new Exception("SetWindowPos failed");
    }
    static void Pump(int ms)
    {
        var watch=Stopwatch.StartNew();
        while(watch.ElapsedMilliseconds<ms)
        {Dispatcher.CurrentDispatcher.Invoke(()=>{},DispatcherPriority.ApplicationIdle);Thread.Sleep(18);}
        DwmFlush();
    }
    [STAThread] static void Main(string[] args) => Run(args);
    static void Run(string[] args)
    {
        // Main is invoked by .NET before WPF UI is created; ensure STA in entry declaration below.
        string output=Path.GetFullPath(args[0]);Directory.CreateDirectory(output);
        var assembly=typeof(MainWindow).Assembly;
        var isolated=Path.Combine(Path.GetTempPath(),"liquid-accept-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(isolated);
        assembly.GetType("AwesomeInterview.NativeDemo.AppPaths")!.GetField("cachedRoot",Static)!.SetValue(null,isolated);
        typeof(Application).GetField("_resourceAssembly",Static)!.SetValue(null,assembly);
        var app=new App();app.InitializeComponent();app.ShutdownMode=ShutdownMode.OnExplicitShutdown;
        var shell=new MainWindow();
        var desktop=Get(shell,"desktop")!;
        ((DispatcherTimer)Get(desktop,"dayTimer")!).Stop();
        ((DispatcherTimer)Get(desktop,"automaticSyncTimer")!).Stop();
        if(Get(desktop,"tray") is IDisposable tray)tray.Dispose();
        var repository=(WorkspaceRepository)shell.GetType().GetProperty("Repository",All)!.GetValue(shell)!;
        if(repository.Api!=null||repository.Current!=null)throw new Exception("Unexpected real account");
        var now=DateTimeOffset.Now.ToOffset(TimeSpan.FromHours(8));var today=now.Date;
        DateTimeOffset At(double h)=>new(today.AddHours(h),TimeSpan.FromHours(8));
        EventData Ev(string id,string name,double from,double to,int priority,bool recurring=false)=>new(){
          Id=id,OwnerId="liquid-synthetic",Type="personal",Title=name,StartAt=At(from),EndAt=At(to),Priority=priority,
          RepeatWeekdays=recurring?new(){((int)today.DayOfWeek+6)%7}:new(),CreatedAt=now,UpdatedAt=now};
        var start=Math.Clamp(now.Hour-2,0,20);
        var snapshot=new Snapshot {SchemaVersion=1,UserId="liquid-synthetic",ServerTime=now,
          Events=new(){Ev("1","设计评审",start,start+4,16),Ev("2","整理实验结果",start+.25,start+2.7,12),
                       Ev("3","阅读与复盘",start+1,start+5,8),Ev("4","每日复习",start,start+4,10,true)},
          Experiences=new(),Todos=new(){new("todo1","liquid-synthetic","整理设计笔记",DateOnly.FromDateTime(today),null,now,now)}};
        repository.GetType().GetProperty("Current",All)!.SetValue(repository,snapshot);
        var presetType=assembly.GetType("AwesomeInterview.NativeDemo.PortableAppearancePreset")!;
        var presets=((IEnumerable)presetType.GetProperty("BuiltIn",Static)!.GetValue(null)!).Cast<object>().ToArray();
        object Preset(string file)=>presets.Single(p=>Equals(p.GetType().GetProperty("FileName",All)!.GetValue(p),file));
        void Apply(string file)
        {
            var setting=Call(Preset(file),"Apply",Get(desktop,"preferences"))!;
            setting.GetType().GetProperty("PortableAutoLockSeconds",All)!.SetValue(setting,0);
            Set(desktop,"preferences",setting);
            if(Get(desktop,"portable")!=null) Call(desktop,"ApplyPortableAppearance");
        }
        var primary=System.Windows.Forms.Screen.PrimaryScreen!.Bounds;
        var backstage=new Window{WindowStyle=WindowStyle.None,ResizeMode=ResizeMode.NoResize,ShowInTaskbar=false,ShowActivated=false,Topmost=true,
            Width=950,Height=700,Left=primary.Left+35,Top=primary.Top+40,Background=Brushes.White};
        var synthetic=new Canvas();backstage.Content=synthetic;
        SetScene(synthetic,"sunset",950,700);
        backstage.Show();Place(backstage,primary.Left+40,primary.Top+50,950,700);Pump(260);
        Window? portable=null;
        try {
            Apply("liquid-glass.json");
            Call(desktop,"TogglePortable");portable=(Window)Get(desktop,"portable")!;
            Place(portable,primary.Left+160,primary.Top+115,620,540);Pump(2400);
            Capture(backstage,portable,output,"01-sunset-timeline.png");
            CheckFrame(desktop,"timeline");
            // Same texture point should not drift across an unchanged sampling cycle.
            var stationaryBefore=CheckFrame(desktop,"stationary before");
            Pump(4600);var stationaryAfter=CheckFrame(desktop,"stationary after");
            Console.WriteLine("Stationary frame reference reused="+ReferenceEquals(stationaryBefore,stationaryAfter)); var a=(byte[])Get(stationaryBefore,"raw")!; var b=(byte[])Get(stationaryAfter,"raw")!; Console.WriteLine("Stationary reconstructed channel mean delta="+a.Zip(b,(x,y)=>Math.Abs(x-y)).Average().ToString("F2")); try { Capture(backstage,portable,output,"01b-sunset-stationary.png"); } catch(Exception e) { Console.WriteLine("Stationary screenshot skipped: "+e.Message); }
            using (var process=Process.GetCurrentProcess())
            {
                var cpu=process.TotalProcessorTime; long memory=process.WorkingSet64;
                var samplesBefore=Convert.ToInt64(Get(desktop,"portableContrastSampleCount"));
                Pump(60000);
                process.Refresh();
                var final=CheckFrame(desktop,"stationary 60s");
                Console.WriteLine($"Static 60s: same texture={ReferenceEquals(stationaryAfter,final)}, CPU seconds={(process.TotalProcessorTime-cpu).TotalSeconds:F2}, working set MiB={memory/1048576d:F1}->{process.WorkingSet64/1048576d:F1}, sampling rounds={Convert.ToInt64(Get(desktop,"portableContrastSampleCount"))-samplesBefore}");
                try { Capture(backstage,portable,output,"01c-sunset-60s.png"); } catch(Exception e) { Console.WriteLine("60s screenshot skipped: "+e.Message); }
            }
            SetScene(synthetic,"sky",950,700);Pump(2100);
            Capture(backstage,portable,output,"02-sky-timeline.png");CheckFrame(desktop,"sky");
            Call(desktop,"SetPortableScene","today");SetScene(synthetic,"white",950,700);Pump(2100);
            Capture(backstage,portable,output,"03-today-white.png");CheckFrame(desktop,"today");
            Call(desktop,"SetPortableScene","week");SetScene(synthetic,"code",950,700);Pump(2100);
            Capture(backstage,portable,output,"04-week-code.png");CheckFrame(desktop,"week");
            Call(desktop,"SetPortableScene","timeline");SetScene(synthetic,"floral",950,700);
            Place(portable,primary.Left+105,primary.Top+90,810,600);Pump(2100);
            Capture(backstage,portable,output,"05-floral-resized.png");CheckFrame(desktop,"resize");
            var secondary=System.Windows.Forms.Screen.AllScreens.FirstOrDefault(screen=>!screen.Primary);
            if(secondary!=null){
                var bounds=secondary.Bounds;
                SetScene(synthetic,"floral",800,600);
                Place(backstage,bounds.Left+80,bounds.Top+80,1200,900);
                Place(portable,bounds.Left+150,bounds.Top+125,930,720);
                Pump(2400);CheckFrame(desktop,"secondary monitor");
                Console.WriteLine("Secondary actual DPI="+VisualTreeHelper.GetDpi(portable).PixelsPerDip*96);
                try { Capture(backstage,portable,output,"06-secondary-dpi.png"); } catch(Exception e) { Console.WriteLine("Secondary screenshot skipped: "+e.Message); }
                SetScene(synthetic,"floral",950,700);
                Place(backstage,primary.Left+40,primary.Top+50,950,700);
                Place(portable,primary.Left+160,primary.Top+115,620,540);Pump(900);
            }
            Call(desktop,"SetPortableLocked",true);Pump(300);
            bool transparent=(GetWindowLong(new WindowInteropHelper(portable).Handle,-20)&0x20)!=0;
            Console.WriteLine("Locked WS_EX_TRANSPARENT="+transparent);
            Call(desktop,"SetPortableLocked",false);Pump(500);
            foreach(var file in new[]{"solid.json","clear-outline.json","soft-silhouette.json","frosted-glass.json","minimal-dark.json","liquid-glass.json"})
            {Apply(file);Pump(750);if(file!="liquid-glass.json" && Get(desktop,"portableLiquidFrame")!=null) throw new Exception("Liquid frame leaked into "+file);Console.WriteLine("style switched "+file);}
            Pump(2100);CheckFrame(desktop,"restored liquid");
            if(repository.Api!=null)throw new Exception("Network API initialized");
        }
        finally {
            if(portable is {IsVisible:true})portable.Close();
            backstage.Close();Set(desktop,"exiting",true);shell.Close();app.Shutdown();
        }
    }
    static object CheckFrame(object desktop,string stage)
    {
        // The precise field is populated after the Liquid presentation commits a frame.
        var field=desktop.GetType().GetFields(All).FirstOrDefault(f=>f.FieldType.Name=="PortableLiquidGlassFrame");
        if(field==null)throw new Exception("Liquid frame field missing");
        var frame=field.GetValue(desktop);
        if(frame==null)throw new Exception("No liquid frame at "+stage);
        Console.WriteLine("frame ready "+stage);return frame;
    }
    static void Capture(Window background,Window portable,string dir,string name)
    {
        var backdropHwnd=new WindowInteropHelper(background).Handle;
        var overlayHwnd=new WindowInteropHelper(portable).Handle;
        GetWindowRect(backdropHwnd,out var r);
        // Reject capture if another window overlaps the controlled synthetic region.
        for(int y=r.Top+4;y<r.Bottom-3;y+=12)
            for(int x=r.Left+4;x<r.Right-3;x+=12)
            {
                IntPtr hit=GetAncestor(WindowFromPoint(new POINT{X=x,Y=y}),2);
                if(hit!=backdropHwnd&&hit!=overlayHwnd)
                    throw new Exception("External window overlapped synthetic screenshot region");
            }
        using var bmp=new D.Bitmap(r.Right-r.Left,r.Bottom-r.Top);
        using var g=D.Graphics.FromImage(bmp);
        g.CopyFromScreen(r.Left,r.Top,0,0,bmp.Size,D.CopyPixelOperation.SourceCopy);
        // Capture only this synthetic backdrop rectangle. Margin sentinel remains visible.
        var sentinel=bmp.GetPixel(4,4);
        if(Math.Abs(sentinel.R-16)>10||Math.Abs(sentinel.G-25)>10||Math.Abs(sentinel.B-44)>10)
            throw new Exception("Synthetic background not fully visible; skip screenshot");
        bmp.Save(Path.Combine(dir,name),D.Imaging.ImageFormat.Png);
    }
    static void SetScene(Canvas c,string style,int width,int height)
    {
        c.Children.Clear();c.Width=width;c.Height=height;
        Color Hex(string h) => (Color)ColorConverter.ConvertFromString(h);
        void Box(double x,double y,double w,double h,Brush b,double radius=0)
        {
            var r=new Rectangle{Width=w,Height=h,RadiusX=radius,RadiusY=radius,Fill=b};
            Canvas.SetLeft(r,x);Canvas.SetTop(r,y);c.Children.Add(r);
        }
        void Label(string s,double x,double y,double fs,Brush b)
        {
            var t=new TextBlock{Text=s,FontSize=fs,Foreground=b,FontFamily=new FontFamily("Segoe UI")};
            Canvas.SetLeft(t,x);Canvas.SetTop(t,y);c.Children.Add(t);
        }
        var palettes= style switch {
            "sky"=>new[]{"#0764B1","#72D0F2","#E4F6FE","#A8DAF5"},
            "floral"=>new[]{"#265F73","#D94583","#F4BECE","#47AA8E"},
            "white"=>new[]{"#F8FAFD","#FFFFFF","#E5EBF0","#F5F7FA"},
            "code"=>new[]{"#182331","#212D3D","#10202B","#303E4B"},
            _=>new[]{"#563E77","#D36C74","#FFBD85","#F8DEA4"} };
        c.Background=new LinearGradientBrush(Hex(palettes[0]),Hex(palettes[2]),45);
        var random=new Random(127);
        for(int i=0;i<24;i++){
            double x=random.NextDouble()*width*.94,y=random.NextDouble()*height*.95;
            var ellipse=new Ellipse{Width=80+random.Next(170),Height=55+random.Next(150),Fill=new SolidColorBrush(Hex(palettes[i%4])){Opacity=.72}};
            Canvas.SetLeft(ellipse,x);Canvas.SetTop(ellipse,y);c.Children.Add(ellipse);
        }
        if(style is "white" or "code"){
            var ink=style=="white"?Brushes.DarkSlateGray:Brushes.LightCyan;
            for(int n=0;n<24;n++)Label(style=="code"?$"{n+1:00}   const task = schedule.map(event => event.title);":$"第 {n+1:00} 行  ·  合成网页文字及细节，用于玻璃验收",36,22+n*27,15,ink);
        }
        Box(0,0,16,16,new SolidColorBrush(Color.FromRgb(16,25,44)));
        Label("合成桌面 · "+style,18,height-28,13,style=="white"?Brushes.DarkSlateGray:Brushes.White);
    }
}
