using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Navigation;
using YouTubeClient.Models;
using YouTubeClient.Services;

namespace YouTubeClient
{
    public sealed partial class PlayerPage : Page
    {
        private readonly YouTubeApiClient _api = new YouTubeApiClient(ServerSettings.Load());

        public PlayerPage()
        {
            this.InitializeComponent();
        }

        protected override void OnNavigatedTo(NavigationEventArgs e)
        {
            var item = e.Parameter as VideoItem;
            if (item == null)
            {
                return;
            }
            TitleText.Text = item.Title;
            Player.Source = _api.GetPlaybackUri(item.Url);
            Player.Play();
        }

        private void OnBackClick(object sender, RoutedEventArgs e)
        {
            Player.Stop();
            Frame.GoBack();
        }
    }
}
