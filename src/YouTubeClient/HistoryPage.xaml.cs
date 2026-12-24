using System;
using System.Collections.ObjectModel;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Media.Imaging;
using Windows.UI.Xaml.Navigation;
using YouTubeClient.Models;
using YouTubeClient.Services;

namespace YouTubeClient
{
    public sealed partial class HistoryPage : Page
    {
        private readonly YouTubeApiClient _api = new YouTubeApiClient(ServerSettings.Load());
        private readonly ObservableCollection<VideoItem> _items = new ObservableCollection<VideoItem>();

        public HistoryPage()
        {
            this.InitializeComponent();
            HistoryList.ItemsSource = _items;
        }

        protected override async void OnNavigatedTo(NavigationEventArgs e)
        {
            var entries = await HistoryStore.LoadAsync();
            _items.Clear();
            foreach (var entry in entries)
            {
                _items.Add(new VideoItem
                {
                    Id = entry.Id,
                    Title = entry.Title,
                    Channel = entry.Channel,
                    Subtitle = entry.Channel,
                    Url = entry.Url,
                    Duration = entry.Duration,
                    ThumbnailUrl = entry.ThumbnailUrl,
                    Cover = string.IsNullOrEmpty(entry.ThumbnailUrl)
                        ? null
                        : new BitmapImage(_api.GetThumbnailUri(entry.ThumbnailUrl, true))
                });
            }
            StatusText.Text = _items.Count == 0 ? "История пуста." : "Записей: " + _items.Count;
        }

        private void OnVideoClick(object sender, ItemClickEventArgs e)
        {
            var item = e.ClickedItem as VideoItem;
            if (item != null)
            {
                Frame.Navigate(typeof(PlayerPage), item);
            }
        }

        private void OnBackClick(object sender, RoutedEventArgs e)
        {
            Frame.GoBack();
        }
    }
}
