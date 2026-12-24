using System;
using System.Threading.Tasks;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Navigation;
using YouTubeClient.Models;
using YouTubeClient.Services;

namespace YouTubeClient
{
    public sealed partial class MainPage : Page
    {
        private YouTubeApiClient _api;

        public MainPage()
        {
            this.InitializeComponent();
            _api = new YouTubeApiClient(ServerSettings.Load());
        }

        protected override void OnNavigatedTo(NavigationEventArgs e)
        {
            _api = new YouTubeApiClient(ServerSettings.Load());
        }

        private async void OnSearchClick(object sender, RoutedEventArgs e)
        {
            await RunSearchAsync();
        }

        private async Task RunSearchAsync()
        {
            var query = QueryBox.Text.Trim();
            if (query.Length == 0)
            {
                StatusText.Text = "Введите поисковый запрос.";
                return;
            }
            SearchButton.IsEnabled = false;
            StatusText.Text = "Поиск…";
            try
            {
                var results = await _api.SearchAsync(query);
                ResultsList.ItemsSource = results;
                StatusText.Text = "Найдено: " + results.Count;
            }
            catch (Exception ex)
            {
                StatusText.Text = "Ошибка сети: " + ex.Message;
            }
            finally
            {
                SearchButton.IsEnabled = true;
            }
        }

        private void OnResultClick(object sender, ItemClickEventArgs e)
        {
            var item = e.ClickedItem as VideoItem;
            if (item != null)
            {
                Frame.Navigate(typeof(PlayerPage), item);
            }
        }

        private void OnSettingsClick(object sender, RoutedEventArgs e)
        {
            Frame.Navigate(typeof(SettingsPage));
        }
    }
}
