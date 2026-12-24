using System;
using System.Threading.Tasks;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Media.Imaging;
using Windows.UI.Xaml.Navigation;
using YouTubeClient.Models;
using YouTubeClient.Services;

namespace YouTubeClient
{
    public sealed partial class PlayerPage : Page
    {
        private readonly ServerSettings _settings;
        private readonly YouTubeApiClient _api;
        private VideoItem _videoItem;
        private VideoInfo _info;
        private TimeSpan? _pendingPosition;
        private bool _fullScreen;

        public PlayerPage()
        {
            this.InitializeComponent();
            _settings = ServerSettings.Load();
            _api = new YouTubeApiClient(_settings);
            QualityBox.SelectedIndex = _settings.LowDataMode ? 0 : 1;
        }

        protected override async void OnNavigatedTo(NavigationEventArgs e)
        {
            _videoItem = e.Parameter as VideoItem;
            if (_videoItem == null)
            {
                return;
            }
            TitleText.Text = _videoItem.Title;
            ChannelText.Text = _videoItem.Channel;
            LoadStream();
            await HistoryStore.AddAsync(_videoItem);
            await LoadInfoAsync();
        }

        private string SelectedQuality()
        {
            var item = QualityBox.SelectedItem as ComboBoxItem;
            return item == null ? "360" : item.Tag as string;
        }

        private void LoadStream()
        {
            if (_videoItem == null)
            {
                return;
            }
            StatusText.Text = "Подготовка " + SelectedQuality() + "p…";
            Player.Source = _api.GetPlaybackUri(_videoItem.Url, SelectedQuality());
            Player.Play();
        }

        private async Task LoadInfoAsync()
        {
            try
            {
                _info = await _api.GetVideoInfoAsync(_videoItem.Url);
                if (!string.IsNullOrEmpty(_info.Title))
                {
                    TitleText.Text = _info.Title;
                }
                StatsText.Text = _info.ViewCount.ToString() + " просмотров · "
                    + _info.LikeCount.ToString() + " лайков"
                    + (string.IsNullOrEmpty(_info.UploadDate) ? string.Empty : " · " + _info.UploadDate);
                ChannelText.Text = _info.Channel;
                DescriptionText.Text = _info.Description ?? string.Empty;
                RelatedList.ItemsSource = _info.Related;
                CommentsList.ItemsSource = _info.Comments;
                if (!string.IsNullOrEmpty(_info.ChannelUrl))
                {
                    try
                    {
                        var channelInfo = await _api.GetChannelInfoAsync(_info.ChannelUrl);
                        ChannelText.Text = channelInfo.Title;
                        if (!string.IsNullOrEmpty(channelInfo.ThumbnailUrl))
                        {
                            ChannelAvatar.Source = new BitmapImage(
                                _api.GetThumbnailUri(channelInfo.ThumbnailUrl));
                        }
                    }
                    catch
                    {
                    }
                }
            }
            catch
            {
            }
        }

        private void OnQualityChanged(object sender, SelectionChangedEventArgs e)
        {
            if (_videoItem == null)
            {
                return;
            }
            _pendingPosition = Player.Position;
            LoadStream();
        }

        private void OnMediaOpened(object sender, RoutedEventArgs e)
        {
            if (_pendingPosition.HasValue)
            {
                Player.Position = _pendingPosition.Value;
                _pendingPosition = null;
            }
            StatusText.Text = string.Empty;
        }

        private void OnMediaFailed(object sender, ExceptionRoutedEventArgs e)
        {
            StatusText.Text = "Ошибка воспроизведения: " + e.ErrorMessage;
        }

        private void OnDescriptionClick(object sender, RoutedEventArgs e)
        {
            DescriptionText.Visibility = DescriptionText.Visibility == Visibility.Visible
                ? Visibility.Collapsed
                : Visibility.Visible;
        }

        private void OnChannelClick(object sender, RoutedEventArgs e)
        {
            if (_info == null || string.IsNullOrEmpty(_info.ChannelUrl))
            {
                return;
            }
            var channel = new ChannelItem
            {
                Title = _info.Channel,
                Url = _info.ChannelUrl,
                Cover = ChannelAvatar.Source as BitmapImage
            };
            Frame.Navigate(typeof(ChannelPage), channel);
        }

        private void OnRelatedClick(object sender, ItemClickEventArgs e)
        {
            var item = e.ClickedItem as VideoItem;
            if (item != null)
            {
                Frame.Navigate(typeof(PlayerPage), item);
            }
        }

        private void OnFullScreenClick(object sender, RoutedEventArgs e)
        {
            _fullScreen = !_fullScreen;
            if (_fullScreen)
            {
                PlayerRow.Height = new GridLength(1, GridUnitType.Star);
                InfoScroll.Visibility = Visibility.Collapsed;
            }
            else
            {
                PlayerRow.Height = new GridLength(220);
                InfoScroll.Visibility = Visibility.Visible;
            }
        }

        private void OnBackClick(object sender, RoutedEventArgs e)
        {
            Player.Stop();
            Frame.GoBack();
        }
    }
}
