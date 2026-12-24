using System;
using System.Threading.Tasks;
using Windows.Web.Http;
using YouTubeClient.Models;

namespace YouTubeClient.Networking
{
    public sealed class AppNetworkTransport : IDisposable
    {
        private readonly HttpClient _client = new HttpClient();
        private readonly ServerSettings _settings;

        public AppNetworkTransport(ServerSettings settings)
        {
            _settings = settings;
            Timeout = TimeSpan.FromSeconds(60);
        }

        public TimeSpan Timeout { get; set; }

        public Task<string> GetStringAsync(string pathAndQuery)
        {
            return SendAsync(HttpMethod.Get, pathAndQuery, null);
        }

        public Task<string> PostStringAsync(string pathAndQuery, string content)
        {
            return SendAsync(HttpMethod.Post, pathAndQuery, content);
        }

        public Task<string> DeleteAsync(string pathAndQuery)
        {
            return SendAsync(HttpMethod.Delete, pathAndQuery, null);
        }

        private async Task<string> SendAsync(HttpMethod method, string pathAndQuery, string content)
        {
            var uri = new Uri(_settings.BaseAddress + pathAndQuery);
            var request = new HttpRequestMessage(method, uri);
            request.Headers.Add("X-Api-Token", _settings.Token ?? string.Empty);
            if (content != null)
            {
                request.Content = new HttpStringContent(content);
            }
            var responseTask = _client.SendRequestAsync(request).AsTask();
            var completed = await Task.WhenAny(responseTask, Task.Delay(Timeout));
            if (completed != responseTask)
            {
                throw new TimeoutException("Request timed out after 60 seconds.");
            }
            using (HttpResponseMessage response = await responseTask)
            {
                response.EnsureSuccessStatusCode();
                return await response.Content.ReadAsStringAsync();
            }
        }

        public void Dispose()
        {
            _client.Dispose();
        }
    }
}
