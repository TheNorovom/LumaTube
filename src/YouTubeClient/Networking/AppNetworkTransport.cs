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
            _client.Timeout = TimeSpan.FromSeconds(30);
        }

        public async Task<string> GetStringAsync(string pathAndQuery)
        {
            var uri = new Uri(_settings.BaseAddress + pathAndQuery);
            var request = new HttpRequestMessage(HttpMethod.Get, uri);
            request.Headers.Add("X-Api-Token", _settings.Token ?? string.Empty);
            using (HttpResponseMessage response = await _client.SendRequestAsync(request))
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
