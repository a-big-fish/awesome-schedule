using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;

namespace AwesomeInterview.NativeDemo;

internal partial class LoginPasswordField : UserControl
{
    public LoginPasswordField() => InitializeComponent();

    internal string Password => Plain.Visibility == Visibility.Visible ? Plain.Text : Masked.Password;
    internal bool IsEmpty
    {
        get
        {
            if (Plain.Visibility == Visibility.Visible) return Plain.Text.Length == 0;
            using var secret = Masked.SecurePassword;
            return secret.Length == 0;
        }
    }

    internal void Clear()
    {
        Plain.Clear();
        Masked.Clear();
        SetMode(false);
    }

    void ToggleVisibility(object sender, RoutedEventArgs args)
    {
        bool reveal = Plain.Visibility != Visibility.Visible;
        if (reveal)
        {
            Plain.Text = Masked.Password;
            Masked.Clear();
            Plain.CaretIndex = Plain.Text.Length;
        }
        else
        {
            Masked.Password = Plain.Text;
            Plain.Clear();
        }
        SetMode(reveal);
        if (reveal) Plain.Focus();
        else Masked.Focus();
    }

    void SetMode(bool reveal)
    {
        Masked.Visibility = reveal ? Visibility.Collapsed : Visibility.Visible;
        Plain.Visibility = reveal ? Visibility.Visible : Visibility.Collapsed;
        Toggle.Content = reveal ? "隐藏" : "显示";
        AutomationProperties.SetName(Toggle, Toggle.Content + "密码");
    }
}
