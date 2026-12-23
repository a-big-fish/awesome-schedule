using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using AwesomeInterview.NativeDemo.Data;
using static AwesomeInterview.NativeDemo.WorkspaceControls;

namespace AwesomeInterview.NativeDemo;

internal sealed partial class InterviewWorkspace(MainWindow shell, SchedulePages schedule, ExperienceWorkspace experiences) : WorkspacePage(shell)
{
    string interviewQuery="",interviewStatus="all";int interviewPage=1;
    int resumeGeneration;
    CancellationTokenSource? resumeUpload;
    internal void ShowInterviewHome()=>Run(ShowResumeAsync);
    static Button InterviewButton(string title,Action action,double maxWidth=240)
    {
        var button=Button(title,action);
        button.MinHeight=38;button.Height=38;button.Padding=new Thickness(14,0,14,0);button.FontSize=13;
        button.Margin=new Thickness(0,0,8,8);button.MinWidth=0;button.VerticalContentAlignment=VerticalAlignment.Center;
        button.Content=new TextBlock{Text=title,TextTrimming=TextTrimming.CharacterEllipsis,MaxWidth=maxWidth,VerticalAlignment=VerticalAlignment.Center};
        button.ToolTip=title;
        System.Windows.Automation.AutomationProperties.SetName(button,title);
        return button;
    }
    internal void ShowInterviews()
    {
        Begin(PageRoute.Interviews,"我的面试","面试列表","按待进行 / 已结束分组查看；进入会议或把问题整理成面经");if(NeedAccount())return;
        var bar=new WrapPanel();bar.Children.Add(InterviewButton("返回简历",()=>Run(ShowResumeAsync)));bar.Children.Add(InterviewButton("＋ 添加面试",()=>schedule.ShowEditor(null,null,"interview")));Content.Children.Add(bar);
        var filters=new DockPanel{Margin=new(0,8,0,18)};
        var statusFilter=new ComboBox{ItemsSource=new[]{"全部","待进行","已结束"},SelectedIndex=interviewStatus=="upcoming"?1:interviewStatus=="finished"?2:0,Width=140,MinHeight=38,Height=38,FontSize=13,Margin=new(0,0,8,8)};
        var query=new TextBox{Text=interviewQuery,MinWidth=240,Height=38,FontSize=13,Margin=new(0,0,8,8),VerticalContentAlignment=VerticalAlignment.Center,ToolTip="搜索标题、岗位或备注"};
        var apply=InterviewButton("搜索",()=>{interviewQuery=query.Text.Trim();interviewStatus=statusFilter.SelectedIndex==1?"upcoming":statusFilter.SelectedIndex==2?"finished":"all";interviewPage=1;ShowInterviews();});
        DockPanel.SetDock(apply,Dock.Right);filters.Children.Add(apply);DockPanel.SetDock(statusFilter,Dock.Right);filters.Children.Add(statusFilter);filters.Children.Add(query);Content.Children.Add(filters);
        var now=DateTimeOffset.UtcNow;
        var groups=InterviewListProjection.Select(Repository.Current!.Events,interviewQuery,interviewStatus,now);
        int total=groups.Upcoming.Count+groups.Finished.Count;
        int pages=Math.Max(1,(total+19)/20);interviewPage=Math.Clamp(interviewPage,1,pages);
        Paragraph($"共 {total} 场面试 · 待进行 {groups.Upcoming.Count} · 已结束 {groups.Finished.Count}"+(groups.AllDay.Count>0?$" · 全天/其他 {groups.AllDay.Count}":"")+(Repository.Online?"":" · 本机缓存"));
        if(pages>1)Paragraph($"第 {interviewPage}/{pages} 页 · 本页 {Math.Min(20,total-(interviewPage-1)*20)} 场");
        if(total==0)Paragraph(groups.AllDay.Count>0?$"没有符合条件的面试；另有 {groups.AllDay.Count} 条全天 / 其他事件，见下方。":"没有符合条件的面试；可以添加日程或调整搜索条件。");
        int skip=(interviewPage-1)*20;
        int upcomingOnPage=Math.Clamp(groups.Upcoming.Count-skip,0,20);
        var upcomingPage=groups.Upcoming.Skip(skip).Take(upcomingOnPage);
        var finishedPage=groups.Finished.Skip(Math.Max(0,skip-groups.Upcoming.Count)).Take(20-upcomingOnPage);
        RenderGroup("待进行面试",groups.Upcoming.Count,upcomingPage);
        RenderGroup("已结束面试",groups.Finished.Count,finishedPage);
        if(total>0){
            var paging=new WrapPanel();if(interviewPage>1)paging.Children.Add(InterviewButton("上一页",()=>{interviewPage--;ShowInterviews();}));if(interviewPage<pages)paging.Children.Add(InterviewButton("下一页",()=>{interviewPage++;ShowInterviews();}));Content.Children.Add(paging);
        }
        if(groups.AllDay.Count>0)Content.Children.Add(AllDayInterviews(groups.AllDay));
        void RenderGroup(string title,int count,IEnumerable<EventData> entries){
            var rows=entries.ToList();if(rows.Count==0)return;
            var heading=Text($"{title} · 共 {count} 场",16,margin:new(0,0,0,10));heading.FontWeight=FontWeights.SemiBold;Content.Children.Add(heading);
            foreach(var item in rows)Content.Children.Add(InterviewCard(item));
        }
        Border InterviewCard(EventData item){
            var body=new StackPanel();body.Children.Add(Text(item.Title,20));
            var meta=new List<string>{InterviewListProjection.WhenText(item)};
            if(!string.IsNullOrWhiteSpace(item.Position))meta.Add(item.Position!);
            if(item.CancelledAt!=null)meta.Add("已取消");else if(item.CompletedAt!=null)meta.Add("已完成");
            body.Children.Add(Text(string.Join(" · ",meta),13,"#64748B",new(0,8,0,16)));
            var actions=new WrapPanel();actions.Children.Add(InterviewButton("查看日程",()=>schedule.ShowEventDetail(item)));
            if(item.MeetingUrl!=null&&item.CancelledAt==null)actions.Children.Add(InterviewButton("点击入会",()=>OpenLink(item.MeetingUrl)));
            actions.Children.Add(InterviewButton("简历",()=>Run(ShowResumeAsync)));
            var notes=Repository.Current.Experiences.Where(e=>e.LinkedEventId==item.Id).ToList();
            foreach(var note in notes)actions.Children.Add(InterviewButton("面经 · "+note.Title,()=>experiences.ShowExperienceDetail(note),220));
            actions.Children.Add(InterviewButton("＋ 记录面经",()=>experiences.EditExperienceMetadata(null,item)));
            body.Children.Add(actions);return Surface(body);
        }
        Expander AllDayInterviews(IReadOnlyList<EventData> rows){
            var body=new StackPanel();
            body.Children.Add(Text("这些事件没有具体时段（00:00–00:00、零时长或全天），通常不是真正的面试，所以单独放在这里；仍可查看日程或记录面经。",13,"#64748B",new(0,0,0,12)));
            foreach(var item in rows)body.Children.Add(InterviewCard(item));
            return new Expander{Header=$"全天 / 其他 · {rows.Count}",Content=body,Margin=new(0,6,0,0),IsExpanded=false};
        }
    }
    async Task ShowResumeAsync()
    {
        Begin(PageRoute.Resume,"我的面试","我的面试","简历、日程与面试计划；本机版本先显示，同步时只下载有变化的版本");if(NeedAccount())return;
        int generation=++resumeGeneration;var api=Repository.Api!;string owner=Repository.Current!.UserId;
        var feedback=Text("正在读取缓存…",13,"#64748B",new(0,12,0,12));var host=new StackPanel();CachedDocument? cached=null;
        var tools=new WrapPanel();tools.Children.Add(InterviewButton("面试列表",ShowInterviews));tools.Children.Add(InterviewButton("＋ 添加面试",()=>schedule.ShowEditor(null,null,"interview")));tools.Children.Add(InterviewButton("上传/替换 PDF",()=>Run(UploadResumeAsync)));tools.Children.Add(InterviewButton("取消上传",()=>resumeUpload?.Cancel()));Content.Children.Add(tools);
        Content.Children.Add(feedback);Content.Children.Add(ResumeColumns(host));
        tools.Children.Add(InterviewButton("查看上一版本",()=>Run(async()=>{var previous=await Repository.ReadDocumentAsync(true);if(Route != PageRoute.Resume||generation!=resumeGeneration||Repository.Api!=api||Repository.Current?.UserId!=owner)return;if(previous==null){feedback.Text="暂无上一版本，成功替换过简历后会自动保留。";return;}host.Children.Clear();host.Children.Add(DocumentPageViewer.Build(previous.Document, Viewport.ActualHeight));feedback.Text="上一版本 · "+previous.Document.FileName;})));
        try{cached=await Repository.ReadDocumentAsync();}catch(Exception e)when(WorkspaceRepository.Expected(e)){feedback.Text="缓存不可用，联网后可重新获取。";}
        if(Route != PageRoute.Resume||generation!=resumeGeneration||Repository.Api!=api||Repository.Current?.UserId!=owner)return;
        if(cached!=null){feedback.Text=$"本机版本 · {cached.FetchedAt:yyyy-MM-dd HH:mm}";host.Children.Add(DocumentPageViewer.Build(cached.Document, Viewport.ActualHeight));}
        async Task LoadResumeAsync(bool force)
        {
            if(!Repository.Online){feedback.Text=cached==null?"离线且没有已缓存简历。":"当前离线，显示已缓存简历。";return;}
            try{
                var state=await api.GetAsync<ResumeState>("api/mobile/v1/workspace/resume");
                if(Route != PageRoute.Resume||generation!=resumeGeneration||Repository.Api!=api||Repository.Current?.UserId!=owner)return;
                if(state.Resume==null){host.Children.Clear();feedback.Text="尚未上传简历。";return;}
                if(!force&&cached?.Document.Version==state.Resume.Version){feedback.Text="已是最新版本 · "+state.Resume.FileName;return;}
                feedback.Text="正在下载并准备分页预览…";
                var document=await api.DocumentAsync("api/mobile/v1/workspace/resume/document");
                if(Route != PageRoute.Resume||generation!=resumeGeneration||Repository.Api!=api||Repository.Current?.UserId!=owner)return;
                await Repository.SaveDocumentAsync(document);cached=new(owner,DateTimeOffset.UtcNow,document);host.Children.Clear();host.Children.Add(DocumentPageViewer.Build(document, Viewport.ActualHeight));feedback.Text=state.Resume.FileName+" · 已缓存，可离线阅读";
            }catch(Exception e)when(WorkspaceRepository.Expected(e)){feedback.Text=WorkspaceRepository.Explain(e)+(cached!=null?" 已保留旧版本。":"");}
        }
        async Task UploadResumeAsync()
        {
            if(!Repository.Online){feedback.Text="上传需要联网。";return;}
            var picker=new Microsoft.Win32.OpenFileDialog{Filter="PDF 简历|*.pdf"};if(picker.ShowDialog(Owner)!=true)return;
            if(new FileInfo(picker.FileName).Length>20*1024*1024){feedback.Text="文件不能超过20MB。";return;}
            resumeUpload?.Cancel();resumeUpload?.Dispose();resumeUpload=new();var cancellation=resumeUpload.Token;
            try{
                var progress=new Progress<double>(value=>feedback.Text=value>=1?"上传完成，服务端正在解析…":$"正在上传 {value:P0}");
                feedback.Text="正在上传…";
                await api.UploadAsync<ResumeState>("api/mobile/v1/workspace/resume",picker.FileName,"resume",progress,cancellation);
                if(Repository.Api==api&&Repository.Current?.UserId==owner&&Route == PageRoute.Resume&&generation==resumeGeneration)await LoadResumeAsync(true);
            }catch(OperationCanceledException){
                feedback.Text="上传已取消或超时，正在检查服务端版本。";
                if(Route == PageRoute.Resume && generation==resumeGeneration)await LoadResumeAsync(false);
            }
            catch(Exception e)when(WorkspaceRepository.Expected(e)){feedback.Text=WorkspaceRepository.Explain(e);}
        }
        if(Repository.Online)await LoadResumeAsync(false);else if(cached==null)feedback.Text="离线且没有已缓存简历。";
    }
}
