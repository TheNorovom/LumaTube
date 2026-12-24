using System;
using System.Diagnostics;
using System.Threading.Tasks;
using Windows.ApplicationModel.DataTransfer;
using Windows.Storage;
using Windows.UI;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;
using Windows.UI.Xaml.Media;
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
        private string _reaction = string.Empty;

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
            ChannelSubscribers.Text = string.Empty;
            LoadReaction();
            LoadStream();
            await HistoryStore.AddAsync(_videoItem);
            await LoadInfoAsync();
        }

        private string SelectedQuality()
        {
            var item = QualityBox.SelectedItem as ComboBoxItem;
            return item == null ? "360" : item.Tag as string;
        }

        private string ReactionKey()
        {
            return "reaction_" + (_videoItem == null ? string.Empty : _videoItem.Id);
        }

        private void LoadReaction()
        {
            _reaction = string.Empty;
            object value;
            if (ApplicationData.Current.LocalSettings.Values.TryGetValue(ReactionKey(), out value))
            {
                _reaction = value as string ?? string.Empty;
            }
            UpdateReactionButtons();
        }

        private void SaveReaction(string value)
        {
            _reaction = value;
            ApplicationData.Current.LocalSettings.Values[ReactionKey()] = value;
            UpdateReactionButtons();
        }

        private void UpdateReactionButtons()
        {
            long likes = _info == null ? 0 : _info.LikeCount;
            LikeButton.Content = "Лайк " + likes;
            DislikeButton.Content = "Дизлайк";
            LikeButton.Background = new SolidColorBrush(_reaction == "like"
                ? ColorHelper.FromArgb(255, 230, 33, 23)
                : ColorHelper.FromArgb(255, 32, 32, 32));
            DislikeButton.Background = new SolidColorBrush(_reaction == "dislike"
                ? ColorHelper.FromArgb(255, 230, 33, 23)
                : ColorHelper.FromArgb(255, 32, 32, 32));
        }

        private void LoadStream()
        {
            if (_videoItem == null)
            {
                return;
            }
            string quality = SelectedQuality();
            StatusText.Text = "Подготовка " + quality + "p…";
            Player.Source = _api.GetPlaybackUri(_videoItem.Url, quality);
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
                StatsText.Text = _info.ViewCount + " просмотров"
                    + (string.IsNullOrEmpty(_info.UploadDate) ? string.Empty : " · " + _info.UploadDate);
                ChannelText.Text = _info.Channel;
                DescriptionText.Text = _info.Description ?? string.Empty;
                RelatedList.ItemsSource = _info.Related;
                CommentsList.ItemsSource = _info.Comments;
                CommentsTabButton.Content = "КОММЕНТАРИИ (" + _info.Comments.Count + ")";
                UpdateReactionButtons();
                if (!string.IsNullOrEmpty(_info.ChannelThumbnail))
                {
                    ChannelAvatar.Source = new BitmapImage(
                        _api.GetThumbnailUri(_info.ChannelThumbnail));
                }
                if (!string.IsNullOrEmpty(_info.ChannelUrl))
                {
                    try
                    {
                        var channelInfo = await _api.GetChannelInfoAsync(_info.ChannelUrl);
                        ChannelText.Text = channelInfo.Title;
                        ChannelSubscribers.Text = channelInfo.SubscriberCount;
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
            if (_videoItem == null || e.AddedItems.Count == 0)
            {
                return;
            }
            var item = e.AddedItems[0] as ComboBoxItem;
            if (item == null)
            {
                return;
            }
            string quality = item.Tag as string;
            if (string.IsNullOrEmpty(quality))
            {
                return;
            }
            _pendingPosition = Player.Position;
            Player.Stop();
            Player.Source = null;
            StatusText.Text = "Загрузка " + quality + "p…";
            Player.Source = _api.GetPlaybackUri(_videoItem.Url, quality);
            Player.Play();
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
            Debug.WriteLine("MediaFailed: " + e.ErrorMessage);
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
                Cover = ChannelAvatar.Source as BitmapImage,
                SubscriberCount = ChannelSubscribers.Text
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

        private void OnLikeClick(object sender, RoutedEventArgs e)
        {
            if (_videoItem != null)
            {
                SaveReaction(_reaction == "like" ? string.Empty : "like");
            }
        }

        private void OnDislikeClick(object sender, RoutedEventArgs e)
        {
            if (_videoItem != null)
            {
                SaveReaction(_reaction == "dislike" ? string.Empty : "dislike");
            }
        }

        private void OnShareClick(object sender, RoutedEventArgs e)
        {
            if (_videoItem == null)
            {
                return;
            }
            var package = new DataPackage();
            package.SetText(_videoItem.Url);
            Clipboard.SetContent(package);
            StatusText.Text = "Ссылка скопирована";
        }

        private void OnRelatedTabClick(object sender, RoutedEventArgs e)
        {
            ShowTab("related");
        }

        private void OnCommentsTabClick(object sender, RoutedEventArgs e)
        {
            ShowTab("comments");
        }

        private void ShowTab(string tab)
        {
            bool related = tab == "related";
            RelatedList.Visibility = related ? Visibility.Visible : Visibility.Collapsed;
            CommentsList.Visibility = related ? Visibility.Collapsed : Visibility.Visible;
            RelatedTabButton.BorderBrush = new SolidColorBrush(related
                ? ColorHelper.FromArgb(255, 230, 33, 23)
                : Colors.Transparent);
            RelatedTabButton.BorderThickness = new Thickness(0, 0, 0, related ? 3 : 0);
            CommentsTabButton.BorderBrush = new SolidColorBrush(related
                ? Colors.Transparent
                : ColorHelper.FromArgb(255, 230, 33, 23));
            CommentsTabButton.BorderThickness = new Thickness(0, 0, 0, related ? 0 : 3);
        }

        private void OnBackClick(object sender, RoutedEventArgs e)
        {
            Player.Stop();
            Frame.GoBack();
        }
    }
}
