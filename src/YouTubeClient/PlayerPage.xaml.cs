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
        private bool _subscribed;
        private bool _channelLoading;

        public PlayerPage()
        {
            this.InitializeComponent();
            _settings = ServerSettings.Load();
            _api = new YouTubeApiClient(_settings);
            QualityBox.SelectedIndex = _settings.LowDataMode ? 0 : 1;
            UpdateSubscribeButton();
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
            ChannelVideoCount.Text = string.Empty;
            _subscribed = false;
            UpdateSubscribeButton();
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

        private string SubscriptionKey()
        {
            string channel = _info != null && !string.IsNullOrEmpty(_info.ChannelUrl)
                ? _info.ChannelUrl
                : (_videoItem == null ? string.Empty : _videoItem.Channel);
            return "subscription_" + channel;
        }

        private void LoadSubscriptionState()
        {
            _subscribed = false;
            object value;
            if (ApplicationData.Current.LocalSettings.Values.TryGetValue(SubscriptionKey(), out value)
                && value is bool)
            {
                _subscribed = (bool)value;
            }
            UpdateSubscribeButton();
        }

        private void UpdateSubscribeButton()
        {
            SubscribeButton.Content = _subscribed ? "Вы подписаны" : "Подписаться";
            SubscribeButton.Background = new SolidColorBrush(_subscribed
                ? ColorHelper.FromArgb(255, 85, 85, 85)
                : ColorHelper.FromArgb(255, 230, 33, 23));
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
                ChannelSubscribers.Text = _info.SubscriberCount ?? string.Empty;
                DescriptionText.Text = _info.Description ?? string.Empty;
                RelatedList.ItemsSource = _info.Related;
                CommentsList.ItemsSource = _info.Comments;
                CommentsTabButton.Content = "КОММЕНТАРИИ (" + _info.Comments.Count + ")";
                UpdateReactionButtons();
                string channelAvatar = !string.IsNullOrEmpty(_info.ChannelAvatar)
                    ? _info.ChannelAvatar
                    : _info.ChannelThumbnail;
                if (!string.IsNullOrEmpty(channelAvatar))
                {
                    ChannelAvatar.Source = new BitmapImage(
                        _api.GetThumbnailUri(channelAvatar));
                }
                if (!string.IsNullOrEmpty(_info.ChannelUrl))
                {
                    try
                    {
                        var channelInfo = await _api.GetChannelInfoAsync(_info.ChannelUrl);
                        if (!string.IsNullOrEmpty(channelInfo.Title))
                        {
                            _info.Channel = channelInfo.Title;
                        }
                        ChannelText.Text = _info.Channel;
                        ChannelSubscribers.Text = channelInfo.SubscriberCount;
                        ChannelVideoCount.Text = channelInfo.VideoCount ?? string.Empty;
                        if (!string.IsNullOrEmpty(channelInfo.ThumbnailUrl))
                        {
                            _info.ChannelThumbnail = channelInfo.ThumbnailUrl;
                            _info.ChannelAvatar = channelInfo.ThumbnailUrl;
                            ChannelAvatar.Source = new BitmapImage(
                                _api.GetThumbnailUri(channelInfo.ThumbnailUrl));
                        }
                    }
                    catch
                    {
                    }
                }
                LoadSubscriptionState();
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
            StatusText.Text = "Подготовка " + quality + "p…";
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

        private async void OnChannelClick(object sender, RoutedEventArgs e)
        {
            if (_channelLoading)
            {
                return;
            }
            _channelLoading = true;
            try
            {
                var channel = await ResolveChannelItemAsync();
                if (channel != null)
                {
                    Frame.Navigate(typeof(ChannelPage), channel);
                }
                else
                {
                    StatusText.Text = "Канал не найден.";
                }
            }
            catch (Exception ex)
            {
                StatusText.Text = "Ошибка загрузки канала: " + ex.Message;
            }
            finally
            {
                _channelLoading = false;
            }
        }

        private async Task<ChannelItem> ResolveChannelItemAsync()
        {
            if (_info != null && !string.IsNullOrEmpty(_info.ChannelUrl))
            {
                return new ChannelItem
                {
                    Title = _info.Channel,
                    Url = _info.ChannelUrl,
                    ThumbnailUrl = !string.IsNullOrEmpty(_info.ChannelAvatar)
                        ? _info.ChannelAvatar
                        : _info.ChannelThumbnail,
                    Cover = ChannelAvatar.Source as BitmapImage,
                    SubscriberCount = ChannelSubscribers.Text
                };
            }
            if (_videoItem != null && !string.IsNullOrEmpty(_videoItem.ChannelUrl))
            {
                return new ChannelItem
                {
                    Title = _videoItem.Channel,
                    Url = _videoItem.ChannelUrl,
                    ThumbnailUrl = _videoItem.ChannelAvatar,
                    Cover = ChannelAvatar.Source as BitmapImage,
                    SubscriberCount = ChannelSubscribers.Text
                };
            }
            string channelName = _videoItem != null
                ? _videoItem.Channel
                : (_info != null ? _info.Channel : string.Empty);
            if (!string.IsNullOrEmpty(channelName))
            {
                var page = await _api.SearchChannelsAsync(channelName, 0, 5);
                foreach (var channel in page.Items)
                {
                    if (!string.IsNullOrEmpty(channel.Url))
                    {
                        if (channel.Cover == null)
                        {
                            channel.Cover = ChannelAvatar.Source as BitmapImage;
                        }
                        return channel;
                    }
                }
            }
            return null;
        }

        private void OnSubscribeClick(object sender, RoutedEventArgs e)
        {
            if (_info == null || string.IsNullOrEmpty(_info.ChannelUrl))
            {
                return;
            }
            _subscribed = !_subscribed;
            ApplicationData.Current.LocalSettings.Values[SubscriptionKey()] = _subscribed;
            UpdateSubscribeButton();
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

        private static string CommentReactionKey(CommentItem comment)
        {
            string value = string.IsNullOrEmpty(comment.Id)
                ? comment.Author + "|" + comment.Text
                : comment.Id;
            unchecked
            {
                int hash = 17;
                foreach (char c in value)
                {
                    hash = hash * 31 + c;
                }
                return "comment_reaction_" + hash.ToString("x8");
            }
        }

        private static string GetCommentReaction(CommentItem comment)
        {
            object value;
            if (ApplicationData.Current.LocalSettings.Values.TryGetValue(
                CommentReactionKey(comment), out value))
            {
                return value as string ?? string.Empty;
            }
            return string.Empty;
        }

        private static void UpdateCommentButton(Button button, CommentItem comment)
        {
            string reaction = GetCommentReaction(comment);
            bool like = string.Equals(button.Content as string, "Лайк", StringComparison.Ordinal);
            bool active = like ? reaction == "like" : reaction == "dislike";
            button.Background = new SolidColorBrush(active
                ? ColorHelper.FromArgb(255, 230, 33, 23)
                : ColorHelper.FromArgb(255, 32, 32, 32));
        }

        private static void ApplyCommentReactions(DependencyObject root)
        {
            int count = VisualTreeHelper.GetChildrenCount(root);
            for (int i = 0; i < count; i++)
            {
                DependencyObject child = VisualTreeHelper.GetChild(root, i);
                var button = child as Button;
                var comment = button == null ? null : button.Tag as CommentItem;
                if (comment != null)
                {
                    UpdateCommentButton(button, comment);
                }
                ApplyCommentReactions(child);
            }
        }

        private void OnCommentsLoaded(object sender, RoutedEventArgs e)
        {
            ApplyCommentReactions(CommentsList);
        }

        private void ChangeCommentReaction(Button button, string reaction)
        {
            if (button == null)
            {
                return;
            }
            var comment = button.Tag as CommentItem;
            if (comment == null)
            {
                return;
            }
            string value = GetCommentReaction(comment) == reaction ? string.Empty : reaction;
            ApplicationData.Current.LocalSettings.Values[CommentReactionKey(comment)] = value;
            var panel = button.Parent as Panel;
            if (panel != null)
            {
                foreach (var child in panel.Children)
                {
                    var other = child as Button;
                    var otherComment = other == null ? null : other.Tag as CommentItem;
                    if (otherComment == comment)
                    {
                        UpdateCommentButton(other, otherComment);
                    }
                }
            }
        }

        private void OnCommentLikeClick(object sender, RoutedEventArgs e)
        {
            ChangeCommentReaction(sender as Button, "like");
        }

        private void OnCommentDislikeClick(object sender, RoutedEventArgs e)
        {
            ChangeCommentReaction(sender as Button, "dislike");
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
