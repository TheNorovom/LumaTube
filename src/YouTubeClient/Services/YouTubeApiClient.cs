using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Windows.Data.Json;
using YouTubeClient.Models;
using YouTubeClient.Networking;

namespace YouTubeClient.Services
{
    public sealed class YouTubeApiClient
    {
        private readonly ServerSettings _settings;
        private readonly AppNetworkTransport _transport;

        public YouTubeApiClient(ServerSettings settings)
        {
            _settings = settings;
            _transport = new AppNetworkTransport(settings);
        }

        public async Task<List<VideoItem>> SearchAsync(string query)
        {
            string json = await _transport.GetStringAsync(
                "/api/search?q=" + Uri.EscapeDataString(query) + "&limit=10");
            var results = new List<VideoItem>();
            var root = JsonObject.Parse(json);
            var array = root.GetNamedArray("results");
            for (uint i = 0; i < array.Count; i++)
            {
                var obj = array.GetObjectAt(i);
                results.Add(new VideoItem
                {
                    Id = obj.GetNamedString("id", string.Empty),
                    Title = obj.GetNamedString("title", string.Empty),
                    Channel = obj.GetNamedString("channel", string.Empty),
                    Url = obj.GetNamedString("url", string.Empty),
                    Duration = FormatDuration(obj.GetNamedNumber("duration", 0))
                });
            }
            return results;
        }

        public async Task<string> CheckStatusAsync()
        {
            return await _transport.GetStringAsync("/api/status");
        }

        public Uri GetPlaybackUri(string videoPageUrl)
        {
            return new Uri(_settings.BaseAddress + "/api/stream?url="
                + Uri.EscapeDataString(videoPageUrl)
                + "&token=" + Uri.EscapeDataString(_settings.Token ?? string.Empty));
        }

        private static string FormatDuration(double seconds)
        {
            int total = (int)seconds;
            return (total / 60).ToString() + ":" + (total % 60).ToString("00");
        }
    }
}
