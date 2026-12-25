using System;
using System.Threading.Tasks;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;
using YouTubeClient.Models;
using YouTubeClient.Services;

namespace YouTubeClient
{
    public sealed partial class SettingsPage : Page
    {
        public SettingsPage()
        {
            this.InitializeComponent();
            var settings = ServerSettings.Load();
            HostBox.Text = settings.Host;
            PortBox.Text = settings.Port.ToString();
            TokenBox.Password = settings.Token;
            LowDataToggle.IsOn = settings.LowDataMode;
        }

        private ServerSettings ReadSettings()
        {
            int port;
            if (!int.TryParse(PortBox.Text.Trim(), out port) || port <= 0 || port > 65535)
            {
                throw new InvalidOperationException("Порт должен быть числом от 1 до 65535.");
            }
            var host = HostBox.Text.Trim();
            if (host.Length == 0)
            {
                throw new InvalidOperationException("Укажите адрес сервера.");
            }
            return new ServerSettings
            {
                Host = host,
                Port = port,
                Token = TokenBox.Password,
                LowDataMode = LowDataToggle.IsOn
            };
        }

        private void UpdateAccountStatus(AccountStatus status)
        {
            AccountStatusText.Text = status.Authenticated
                ? "cookies.txt подключён на сервере"
                : "cookies.txt не подключён на сервере";
        }

        private async Task LoadAccountStatusAsync()
        {
            try
            {
                var api = new YouTubeApiClient(ServerSettings.Load());
                var status = await api.GetAccountStatusAsync();
                UpdateAccountStatus(status);
            }
            catch (Exception ex)
            {
                AccountStatusText.Text = "Статус cookies.txt недоступен";
                StatusText.Text = "Не удалось проверить аккаунт: " + ex.Message;
            }
        }

        private async void OnPageLoaded(object sender, RoutedEventArgs e)
        {
            await LoadAccountStatusAsync();
        }

        private void OnSaveClick(object sender, RoutedEventArgs e)
        {
            try
            {
                ReadSettings().Save();
                StatusText.Text = "Настройки сохранены.";
            }
            catch (Exception ex)
            {
                StatusText.Text = ex.Message;
            }
        }

        private async void OnCheckClick(object sender, RoutedEventArgs e)
        {
            StatusText.Text = "Проверка соединения…";
            try
            {
                var settings = ReadSettings();
                var api = new YouTubeApiClient(settings);
                await api.CheckStatusAsync();
                StatusText.Text = "Сервер отвечает, токен принят.";
            }
            catch (Exception ex)
            {
                StatusText.Text = "Ошибка соединения: " + ex.Message;
            }
        }

        private void OnHistoryClick(object sender, RoutedEventArgs e)
        {
            Frame.Navigate(typeof(HistoryPage));
        }

        private async void OnClearHistoryClick(object sender, RoutedEventArgs e)
        {
            await HistoryStore.ClearAsync();
            StatusText.Text = "История очищена.";
        }

        private void OnBackClick(object sender, RoutedEventArgs e)
        {
            Frame.GoBack();
        }
    }
}
