using System;
using System.Threading.Tasks;
using Windows.ApplicationModel.DataTransfer;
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
                ? "Аккаунт подключён (cookies.txt)"
                : "Гостевой режим";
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
                AccountStatusText.Text = "Гостевой режим";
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

        private async void OnCheckAccountClick(object sender, RoutedEventArgs e)
        {
            StatusText.Text = "Проверка аккаунта…";
            try
            {
                var api = new YouTubeApiClient(ReadSettings());
                var status = await api.GetAccountStatusAsync();
                UpdateAccountStatus(status);
                StatusText.Text = status.Authenticated ? "Аккаунт проверен." : "Гостевой режим.";
            }
            catch (Exception ex)
            {
                StatusText.Text = "Ошибка проверки аккаунта: " + ex.Message;
            }
        }

        private async void OnPasteCookiesClick(object sender, RoutedEventArgs e)
        {
            try
            {
                var content = Clipboard.GetContent();
                string cookies = await content.GetTextAsync();
                if (string.IsNullOrWhiteSpace(cookies))
                {
                    StatusText.Text = "Буфер обмена пуст.";
                    return;
                }
                CookiesBox.Password = cookies;
                StatusText.Text = "Cookies вставлены. Нажмите «Сохранить аккаунт».";
            }
            catch (Exception ex)
            {
                StatusText.Text = "Не удалось прочитать буфер обмена: " + ex.Message;
            }
        }

        private async void OnSaveAccountClick(object sender, RoutedEventArgs e)
        {
            string cookies = CookiesBox.Password;
            CookiesBox.Password = string.Empty;
            if (string.IsNullOrWhiteSpace(cookies))
            {
                StatusText.Text = "Вставьте содержимое cookies.txt.";
                return;
            }
            try
            {
                var api = new YouTubeApiClient(ReadSettings());
                StatusText.Text = "Сохранение аккаунта…";
                var status = await api.SaveCookiesAsync(cookies);
                UpdateAccountStatus(status);
                StatusText.Text = "Аккаунт сохранён на сервере.";
            }
            catch (Exception ex)
            {
                StatusText.Text = "Ошибка сохранения аккаунта: " + ex.Message;
            }
        }

        private async void OnLogoutAccountClick(object sender, RoutedEventArgs e)
        {
            try
            {
                var api = new YouTubeApiClient(ReadSettings());
                var status = await api.DeleteCookiesAsync();
                CookiesBox.Password = string.Empty;
                UpdateAccountStatus(status);
                StatusText.Text = "Выход из аккаунта выполнен.";
            }
            catch (Exception ex)
            {
                StatusText.Text = "Ошибка выхода из аккаунта: " + ex.Message;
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
