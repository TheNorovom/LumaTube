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
    public sealed partial class MainPage : Page
    {
        private YouTubeApiClient _api;
        private readonly ObservableCollection<object> _results = new ObservableCollection<object>();
        private string _currentQuery = string.Empty;
        private string _currentType = "video";
        private int _offset;
        private bool _hasMore = true;
        private bool _loadingMore;
        private bool _initialized;

        public MainPage()
        {
            this.InitializeComponent();
            _api = new YouTubeApiClient(ServerSettings.Load());
            ResultsList.ItemsSource = _results;
        }

        protected override async void OnNavigatedTo(NavigationEventArgs e)
        {
            var settings = ServerSettings.Load();
            _api = new YouTubeApiClient(settings);
            if (!_initialized)
            {
                _initialized = true;
                if (!string.IsNullOrWhiteSpace(settings.Host) && !string.IsNullOrWhiteSpace(settings.Token))
                {
                    await LoadMoreAsync();
                }
                else
                {
                    StatusText.Text = "Укажите адрес сервера и токен в настройках.";
                }
            }
        }

        private string SelectedSearchType()
        {
            var item = SearchTypeBox.SelectedItem as ComboBoxItem;
            return item == null ? "video" : item.Tag as string;
        }

        private async void OnSearchClick(object sender, RoutedEventArgs e)
        {
            await StartSearchAsync();
        }

        private async Task StartSearchAsync()
        {
            var query = QueryBox.Text.Trim();
            if (query.Length == 0)
            {
                StatusText.Text = "Введите поисковый запрос.";
                return;
            }
            _currentQuery = query;
            _currentType = SelectedSearchType();
            _offset = 0;
            _hasMore = true;
            _results.Clear();
            RecommendationsButton.Visibility = Visibility.Visible;
            StatusText.Text = "Поиск…";
            await LoadMoreAsync();
        }

        private async void OnRecommendationsClick(object sender, RoutedEventArgs e)
        {
            QueryBox.Text = string.Empty;
            _currentQuery = string.Empty;
            _currentType = "video";
            _offset = 0;
            _hasMore = true;
            _results.Clear();
            RecommendationsButton.Visibility = Visibility.Collapsed;
            await LoadMoreAsync();
        }

        private async Task LoadMoreAsync()
        {
            if (_loadingMore || !_hasMore)
            {
                return;
            }
            _loadingMore = true;
            try
            {
                int added;
                if (_currentQuery.Length == 0)
                {
                    var page = await _api.GetRecommendationsAsync(_offset, 15);
                    foreach (var item in page.Items)
                    {
                        _results.Add(item);
                    }
                    _hasMore = page.HasMore;
                    added = page.Items.Count;
                }
                else if (_currentType == "channel")
                {
                    var page = await _api.SearchChannelsAsync(_currentQuery, _offset, 15);
                    foreach (var item in page.Items)
                    {
                        _results.Add(item);
                    }
                    _hasMore = page.HasMore;
                    added = page.Items.Count;
                }
                else
                {
                    var page = await _api.SearchVideosAsync(_currentQuery, _offset, 15);
                    foreach (var item in page.Items)
                    {
                        _results.Add(item);
                    }
                    _hasMore = page.HasMore;
                    added = page.Items.Count;
                }
                _offset += added;
                if (added == 0)
                {
                    _hasMore = false;
                }
                StatusText.Text = _currentQuery.Length == 0
                    ? "Рекомендации: " + _results.Count
                    : "Загружено: " + _results.Count;
            }
            catch (Exception ex)
            {
                StatusText.Text = "Ошибка сети: " + ex.Message;
            }
            finally
            {
                _loadingMore = false;
            }
        }

        private void OnResultsLoaded(object sender, RoutedEventArgs e)
        {
            var scrollViewer = VisualTree.FindDescendant<ScrollViewer>(ResultsList);
            if (scrollViewer != null)
            {
                scrollViewer.ViewChanged += OnResultsScrollChanged;
            }
        }

        private async void OnResultsScrollChanged(object sender, ScrollViewerViewChangedEventArgs e)
        {
            var scrollViewer = sender as ScrollViewer;
            if (scrollViewer == null || scrollViewer.ExtentHeight <= scrollViewer.ViewportHeight)
            {
                return;
            }
            if (scrollViewer.VerticalOffset + scrollViewer.ViewportHeight >= scrollViewer.ExtentHeight - 200)
            {
                await LoadMoreAsync();
            }
        }

        private void OnResultClick(object sender, ItemClickEventArgs e)
        {
            var channel = e.ClickedItem as ChannelItem;
            if (channel != null)
            {
                Frame.Navigate(typeof(ChannelPage), channel);
                return;
            }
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
