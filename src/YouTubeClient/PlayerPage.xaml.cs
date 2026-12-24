using System;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;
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
        private TimeSpan? _pendingPosition;

        public PlayerPage()
        {
            this.InitializeComponent();
            _settings = ServerSettings.Load();
            _api = new YouTubeApiClient(_settings);
            if (_settings.LowDataMode)
            {
                QualityBox.SelectedIndex = 0;
            }
            else
            {
                QualityBox.SelectedIndex = 1;
            }
        }

        protected override async void OnNavigatedTo(NavigationEventArgs e)
        {
            _videoItem = e.Parameter as VideoItem;
            if (_videoItem == null)
            {
                return;
            }
            TitleText.Text = _videoItem.Title;
            LoadStream();
            await HistoryStore.AddAsync(_videoItem);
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

        private void OnBackClick(object sender, RoutedEventArgs e)
        {
            Player.Stop();
            Frame.GoBack();
        }
    }
}
