using System;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Navigation;
using YouTubeClient.Networking;

namespace YouTubeClient
{
    public sealed partial class MainPage : Page
    {
        private readonly AppNetworkTransport _transport = new AppNetworkTransport();

        public MainPage()
        {
            this.InitializeComponent();
        }

        private async void OnNetworkCheckClick(object sender, RoutedEventArgs e)
        {
            NetworkCheckButton.IsEnabled = false;
            NetworkStatusText.Text = "Проверка HTTPS…";

            try
            {
                int length = await _transport.GetStringLengthAsync(new Uri("https://www.youtube.com/robots.txt"));
                NetworkStatusText.Text = "HTTPS OK: получено " + length + " символов.";
            }
            catch (Exception ex)
            {
                NetworkStatusText.Text = "Ошибка сети: " + ex.Message;
            }
            finally
            {
                NetworkCheckButton.IsEnabled = true;
            }
        }

        protected override void OnNavigatedFrom(NavigationEventArgs e)
        {
            _transport.Dispose();
            base.OnNavigatedFrom(e);
        }
    }
}
