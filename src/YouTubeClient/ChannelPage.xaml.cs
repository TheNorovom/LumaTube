using System;
using System.Collections.ObjectModel;
using System.Threading.Tasks;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Navigation;
using YouTubeClient.Models;
using YouTubeClient.Services;

namespace YouTubeClient
{
    public sealed partial class ChannelPage : Page
    {
        private readonly YouTubeApiClient _api = new YouTubeApiClient(ServerSettings.Load());
        private readonly ObservableCollection<VideoItem> _videos = new ObservableCollection<VideoItem>();
        private ChannelItem _channel;
        private int _offset;
        private bool _hasMore = true;
        private bool _loadingMore;

        public ChannelPage()
        {
            this.InitializeComponent();
            VideosList.ItemsSource = _videos;
        }

        protected override async void OnNavigatedTo(NavigationEventArgs e)
        {
            _channel = e.Parameter as ChannelItem;
            if (_channel == null)
            {
                return;
            }
            ChannelTitle.Text = _channel.Title;
            UpdateChannelFollowers(_channel.SubscriberCount, _channel.Followers);
            if (_channel.Cover != null)
            {
                ChannelAvatar.Source = _channel.Cover;
            }
            _offset = 0;
            _hasMore = true;
            _videos.Clear();
            await Task.WhenAll(LoadNextPageAsync(), LoadChannelInfoAsync());
        }

        private async Task LoadNextPageAsync()
        {
            if (_loadingMore || !_hasMore || _channel == null)
            {
                return;
            }
            _loadingMore = true;
            try
            {
                var page = await _api.GetChannelVideosAsync(_channel.Url, _offset, 15);
                foreach (var item in page.Items)
                {
                    _videos.Add(item);
                }
                _offset += page.Items.Count;
                _hasMore = page.HasMore && page.Items.Count > 0;
                StatusText.Text = "Загружено видео: " + _videos.Count;
            }
            catch (Exception ex)
            {
                _hasMore = true;
                StatusText.Text = "Ошибка сети: " + ex.Message + " Прокрутите для повтора.";
            }
            finally
            {
                _loadingMore = false;
            }
        }

        private void UpdateChannelFollowers(string subscriberCount, long followers)
        {
            if (string.IsNullOrEmpty(subscriberCount) || subscriberCount == "0 подписчиков")
            {
                subscriberCount = followers > 0
                    ? followers.ToString() + " подписчиков"
                    : "Подписчики: н/д";
            }
            ChannelFollowers.Text = subscriberCount;
        }

        private async Task LoadChannelInfoAsync()
        {
            try
            {
                var info = await _api.GetChannelInfoAsync(_channel.Url);
                if (!string.IsNullOrEmpty(info.Title))
                {
                    ChannelTitle.Text = info.Title;
                }
                UpdateChannelFollowers(info.SubscriberCount, info.Followers);
                ChannelVideoCount.Text = !string.IsNullOrEmpty(info.VideoCount)
                    ? info.VideoCount
                    : (_channel.VideoCount ?? string.Empty);
                ChannelDescription.Text = info.Description ?? string.Empty;
                if (!string.IsNullOrEmpty(info.ThumbnailUrl))
                {
                    ChannelAvatar.Source = new Windows.UI.Xaml.Media.Imaging.BitmapImage(
                        _api.GetThumbnailUri(info.ThumbnailUrl));
                }
            }
            catch
            {
            }
        }

        private void OnVideosLoaded(object sender, RoutedEventArgs e)
        {
            var scrollViewer = VisualTree.FindDescendant<ScrollViewer>(VideosList);
            if (scrollViewer != null)
            {
                scrollViewer.ViewChanged += OnVideosScrollChanged;
            }
        }

        private async void OnVideosScrollChanged(object sender, ScrollViewerViewChangedEventArgs e)
        {
            var scrollViewer = sender as ScrollViewer;
            if (scrollViewer == null || scrollViewer.ExtentHeight <= scrollViewer.ViewportHeight
                || !_hasMore || _loadingMore)
            {
                return;
            }
            if (scrollViewer.VerticalOffset >= scrollViewer.ScrollableHeight - 200)
            {
                await LoadNextPageAsync();
            }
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
