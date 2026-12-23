using System.Windows.Media;
using AwesomeInterview.NativeDemo;
using System.Diagnostics;

PortableContrastChecks.Run((pass, label) => { if (!pass) throw new Exception(label); });
var original=Color.FromRgb(25,44,70);
static Color C(byte r,byte g,byte b)=>Color.FromRgb(r,g,b);
static Color[] P(params Color[] colors) => colors.Length==1 ? Enumerable.Repeat(colors[0],8).ToArray() : colors;
var scenarios = new (string Name, Color[] Pixels, double Opacity)[]
{
    ("white",P(Colors.White),1),("black",P(Colors.Black),1),("neutral gray",P(C(118,118,118)),1),
    ("dark red",P(C(105,8,12)),1),("orange yellow",P(C(255,181,29)),1),
    ("saturated blue",P(Colors.Blue),1),("saturated green",P(Colors.Lime),1),
    ("low chroma",P(C(172,178,181)),1),
    ("black-white edge",P(Colors.Black,Colors.White,Colors.Black,Colors.White,Colors.Black,Colors.White,Colors.Black,Colors.White),1),
    ("dark-light edge",P(C(27,35,51),C(230,220,205),C(27,35,51),C(230,220,205)),1),
    ("photo",P(C(52,68,142),C(113,140,81),C(240,197,101),C(22,29,43),C(108,51,67),C(222,230,245),C(155,160,171),C(0,100,152)),1),
    ("partial opacity .65",P(Colors.White),.65),("partial opacity .25",P(Colors.White),.25),
    ("partial dark .35",P(Colors.Black),.35),("sparse",new[]{C(135,145,157)},1),
};
(Color Ink,Color? Outline) Pick(bool baseline, ReadOnlySpan<Color> background, double opacity, Color previous, Color? neighbor=null)
{
    if (baseline) { var c=BaselinePortableTextContrast.Choose(background,original,opacity,previous); return (c.Ink,c.Outline); }
    var next=PortableTextContrast.Choose(background,original,opacity,previous,neighbor:neighbor);
    return (next.Ink,next.Outline);
}
double Distance(Color first,Color second)
{
    var a=PortableOklch.FromSrgb(first);var b=PortableOklch.FromSrgb(second);
    double dl=a.Lightness-b.Lightness, da=a.Chroma*Math.Cos(a.Hue)-b.Chroma*Math.Cos(b.Hue),db=a.Chroma*Math.Sin(a.Hue)-b.Chroma*Math.Sin(b.Hue);
    return Math.Sqrt(dl*dl+da*da+db*db);
}
var adjacentPixels=Enumerable.Range(0,24).Select(i=>P(C((byte)(128+i/2),(byte)(138+i/2),(byte)(150+i/2)),
    C((byte)(132+i/2),(byte)(141+i/2),(byte)(153+i/2)))).ToArray();
var noisyPixels=Enumerable.Range(0,120).Select(i=>P(C((byte)(123+i%7),(byte)(131+(i*3)%7),(byte)(142+(i*5)%7)),
    C((byte)(124+(i*5)%7),(byte)(132+i%7),(byte)(143+(i*3)%7)))).ToArray();
foreach(bool old in new[]{true,false})
{
    Console.WriteLine($"ALGORITHM={(old?"baseline":"adaptive")}");
    double min=double.MaxValue, minSum=0, meanSum=0; int passed=0, outlined=0,target=0;
    foreach(var scenario in scenarios)
    {
        var c=Pick(old,scenario.Pixels,scenario.Opacity,original);
        var cr=PortableTextContrast.MeasureContrast(scenario.Pixels,c.Ink,scenario.Opacity);
        min=Math.Min(min,cr.Minimum);minSum+=cr.Minimum;meanSum+=cr.Mean;
        if(cr.Minimum>=4.5)passed++;if(cr.Minimum>=7)target++;if(c.Outline!=null)outlined++;
        Console.WriteLine($"{scenario.Name}: {cr.Minimum:F3}/{cr.Mean:F3}, {c.Outline!=null}, {c.Ink}");
    }
    Color prior=original; double neighborSum=0;int neighborFail=0;
    for (int i=0;i<adjacentPixels.Length;i++)
    {
        var selected=Pick(old,adjacentPixels[i],1,prior,i==0?null:prior);
        if(i>0)neighborSum+=Distance(prior,selected.Ink);
        if(PortableTextContrast.MeasureContrast(adjacentPixels[i],selected.Ink,1).Minimum<4.5)neighborFail++;
        prior=selected.Ink;
    }
    prior=Pick(old,noisyPixels[0],1,original).Ink;int switches=0,noiseFail=0;
    foreach(var pixels in noisyPixels)
    {
        var c=Pick(old,pixels,1,prior);
        if(c.Ink!=prior)switches++;
        if(PortableTextContrast.MeasureContrast(pixels,c.Ink,1).Minimum<4.5)noiseFail++;
        prior=c.Ink;
    }
    // warm static/dynamic palettes and JIT. The measured path is changed glyph decision,
    // not screen capture or history's unchanged-frame fast path.
    for(int k=0;k<3000;k++){var scenario=scenarios[k%scenarios.Length];_ = Pick(old,scenario.Pixels,scenario.Opacity,original);}
    const int rounds=12000; var micros=new double[5];var allocations=new double[5]; int checksum=0;
    for(int run=0;run<5;run++)
    {
        long allocated=GC.GetAllocatedBytesForCurrentThread(), start=Stopwatch.GetTimestamp();
        for(int k=0;k<rounds;k++){var scenario=scenarios[k%scenarios.Length];var c=Pick(old,scenario.Pixels,scenario.Opacity,original);checksum^=c.Ink.R;}
        micros[run]=Stopwatch.GetElapsedTime(start).TotalMilliseconds*1000/rounds;
        allocations[run]=(GC.GetAllocatedBytesForCurrentThread()-allocated)/(double)rounds;
    }
    Array.Sort(micros);Array.Sort(allocations);
    Console.WriteLine($"SUMMARY min={min:F3},avgMin={minSum/scenarios.Length:F3},avgMean={meanSum/scenarios.Length:F3},pass={passed}/{scenarios.Length},target7={target}/{scenarios.Length},outline={outlined}/{scenarios.Length},neighborDelta={neighborSum/(adjacentPixels.Length-1):F5},neighborFail={neighborFail},noiseSwitches={switches},noiseFail={noiseFail},us={micros[2]:F3},bytes={allocations[2]:F2},checksum={checksum}");
}
