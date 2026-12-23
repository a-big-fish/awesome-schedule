using System;
using System.Linq;
using System.Collections.Generic;
using System.Collections;
using System.Reflection;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Interop;
using System.Runtime.InteropServices;
using System.Windows.Threading;
using Color=System.Windows.Media.Color;
using Brushes=System.Windows.Media.Brushes;
using Brush=System.Windows.Media.Brush;
using FontFamily=System.Windows.Media.FontFamily;
using Point=System.Windows.Point;
using Size=System.Windows.Size;
using TextBlock=System.Windows.Controls.TextBlock;
using AwesomeInterview.NativeDemo;

static class VisualAcceptance
{
    const BindingFlags All = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
    [STAThread] static void Main(string[] args)
    {
        var assembly = Assembly.Load("AwesomeInterview.NativeDemo");
        var labelType = assembly.GetType("AwesomeInterview.NativeDemo.PortableGlyphText")!;
        var original = Color.FromRgb(38, 54, 80);
        const int width=1120, height=570;
        var canvas = new Canvas { Width=width, Height=height, Background=Brushes.White };
        Color[][] rows = [
            [Colors.White, Color.FromRgb(218,220,224), Colors.Black, Color.FromRgb(30,38,54)],
            [Color.FromRgb(151,30,42), Color.FromRgb(239,166,41), Color.FromRgb(11,72,175), Color.FromRgb(15,142,75)],
            [Color.FromRgb(193,209,231), Color.FromRgb(216,225,239), Color.FromRgb(195,215,230), Color.FromRgb(221,229,235)],
            [Color.FromRgb(35,40,47), Colors.White, Color.FromRgb(32,37,50), Colors.White]
        ];
        const int rowH=122, top=52, strip=280;
        AddText(canvas, args[0], 20, 14, 25, Brushes.Black);
        var labels = new List<(TextBlock Label,int Row,double X,double Y)>();
        string[] captions = ["黑白与中性灰 · 实际字形簇", "深红 / 橙黄 / 饱和蓝 / 绿色", "相邻字形背景略变", "深浅窗口交界 · 混合采样"];
        for(int row=0; row<rows.Length;row++)
        {
            int y=top+row*rowH;
            for(int col=0;col<4;col++)
            {
                var box=new Border {Background=new SolidColorBrush(rows[row][col]),Width=strip,Height=rowH-8};
                Canvas.SetLeft(box,col*strip);Canvas.SetTop(box,y);canvas.Children.Add(box);
            }
            AddText(canvas,captions[row],18,y+5,13,row==1||row==3?Brushes.White:Brushes.Black);
            // Text is intentionally positioned so several glyph clusters cross a background seam.
            var label=(TextBlock)Activator.CreateInstance(labelType,true)!;
            label.Text="随身日程  Adaptive Color  计划 123  保持清晰  ABC";
            label.FontSize=35; label.FontFamily=new FontFamily("Microsoft YaHei UI");
            label.FontWeight=FontWeights.SemiBold; label.Foreground=new SolidColorBrush(original);
            label.Width=width-36; Canvas.SetLeft(label,18);Canvas.SetTop(label,y+43);canvas.Children.Add(label);
            labels.Add((label,row,18,y+43));
        }
        canvas.Measure(new Size(width,height));canvas.Arrange(new Rect(0,0,width,height));canvas.UpdateLayout();
        // WPF native drawing must exist before the glyph extraction.
        var preliminary=new RenderTargetBitmap(width,height,96,96,PixelFormats.Pbgra32); preliminary.Render(canvas);
        int glyphCount=0, outlines=0;
        foreach(var (label,row,x,y) in labels)
        {
            var layout=labelType.GetMethod("PrepareGlyphs",All)!.Invoke(label,null)!;
            var glyphs=(IEnumerable)layout.GetType().GetProperty("Glyphs",All)!.GetValue(layout)!;
            foreach(var glyph in glyphs)
            {
                var type=glyph.GetType();
                var points=(Point[])type.GetProperty("SamplePoints",All)!.GetValue(glyph)!;
                var colors=points.Select(p=>rows[row][Math.Clamp((int)((x+p.X)/strip),0,3)]).ToArray();
                var choice=PortableTextContrast.Choose(colors,original,1,original);
                ((SolidColorBrush)type.GetProperty("Fill",All)!.GetValue(glyph)!).Color=choice.Ink;
                var outline=(SolidColorBrush)type.GetProperty("Outline",All)!.GetValue(glyph)!;
                if (choice.Outline is Color ink){outline.Color=ink;outline.Opacity=.95;outlines++;}
                else outline.Opacity=0;
                glyphCount++;
            }
        }
        var bitmap=new RenderTargetBitmap(width,height,96,96,PixelFormats.Pbgra32);bitmap.Render(canvas);
        var encoder=new PngBitmapEncoder();encoder.Frames.Add(BitmapFrame.Create(bitmap));
        using var file=File.Create(args[1]);encoder.Save(file);
        Console.WriteLine($"WPF glyph clusters: {glyphCount}; outlined: {outlines}; {width}x{height}");
        CheckMonitors(labelType);
    }
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr hwnd);
    static void CheckMonitors(Type labelType)
    {
        foreach(var screen in System.Windows.Forms.Screen.AllScreens)
        {
            var bounds=screen.Bounds;
            var parameters=new HwndSourceParameters("Isolated synthetic glyph DPI")
            {
                PositionX=bounds.Left+40, PositionY=bounds.Top+40, Width=400, Height=140, WindowStyle=0
            };
            using var source=new HwndSource(parameters);
            var label=(TextBlock)Activator.CreateInstance(labelType,true)!;
            label.Text="文字A12 é";label.FontFamily=new FontFamily("Microsoft YaHei UI");
            label.FontSize=24;label.Foreground=new SolidColorBrush(Colors.Black);
            source.RootVisual=label;
            label.Measure(new Size(300,80));label.Arrange(new Rect(0,0,300,80));label.UpdateLayout();
            var warm=new RenderTargetBitmap(300,80,96,96,PixelFormats.Pbgra32);warm.Render(label);
            var layout=labelType.GetMethod("PrepareGlyphs",All)!.Invoke(label,null)!;
            var glyphs=(IEnumerable)layout.GetType().GetProperty("Glyphs",All)!.GetValue(layout)!;
            uint dpi=GetDpiForWindow(source.Handle);
            double layoutDpi=VisualTreeHelper.GetDpi(label).PixelsPerDip*96;
            int count=0,samples=0;
            foreach(var glyph in glyphs)
            {
                count++;
                var points=(Point[])glyph.GetType().GetProperty("SamplePoints",All)!.GetValue(glyph)!;
                foreach(var point in points)
                {
                    var physical=label.PointToScreen(point);
                    if(!bounds.Contains((int)physical.X,(int)physical.Y)) throw new Exception("Glyph sample mapped outside monitor");
                    samples++;
                }
            }
            if(count<5 || samples==0 || Math.Abs(dpi-layoutDpi)>1) throw new Exception("DPI glyph test failed");
            Console.WriteLine($"Hidden WPF window: monitor {bounds.Width}x{bounds.Height}; OS DPI {dpi}; glyph DPI {layoutDpi:0}; clusters {count}; sample points {samples}");
        }
    }

    static void AddText(Canvas canvas,string text,double x,double y,double size,Brush brush)
    {
        var block=new TextBlock{Text=text,FontFamily=new FontFamily("Microsoft YaHei UI"),FontSize=size,Foreground=brush};
        Canvas.SetLeft(block,x);Canvas.SetTop(block,y);canvas.Children.Add(block);
    }
}
