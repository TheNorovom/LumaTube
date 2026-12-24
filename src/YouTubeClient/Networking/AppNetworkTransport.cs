using System;
using System.Threading.Tasks;
using Windows.Web.Http;

namespace YouTubeClient.Networking
{
    public sealed class AppNetworkTransport : IDisposable
    {
        private readonly HttpClient _client = new HttpClient();

        public async Task<int> GetStringLengthAsync(Uri uri)
        {
            using (HttpResponseMessage response = await _client.GetAsync(uri))
            {
                response.EnsureSuccessStatusCode();
                string body = await response.Content.ReadAsStringAsync();
                return body.Length;
            }
        }

        public void Dispose()
        {
            _client.Dispose();
        }
    }
}
