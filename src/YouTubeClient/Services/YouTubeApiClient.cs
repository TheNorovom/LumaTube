using System;
using System.Threading.Tasks;
using Windows.Data.Json;
using Windows.UI.Xaml.Media.Imaging;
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

        public async Task<SearchPage<VideoItem>> GetRecommendationsAsync(int offset, int limit)
        {
            string json = await _transport.GetStringAsync(
                "/api/recommendations?offset=" + offset + "&limit=" + limit);
            return ParseVideos(json);
        }

        public async Task<SearchPage<VideoItem>> SearchVideosAsync(string query, int offset, int limit)
        {
            string json = await _transport.GetStringAsync(
                "/api/search?q=" + Uri.EscapeDataString(query)
                + "&type=video&offset=" + offset + "&limit=" + limit);
            return ParseVideos(json);
        }

        public async Task<SearchPage<ChannelItem>> SearchChannelsAsync(string query, int offset, int limit)
        {
            string json = await _transport.GetStringAsync(
                "/api/search?q=" + Uri.EscapeDataString(query)
                + "&type=channel&offset=" + offset + "&limit=" + limit);
            var root = JsonObject.Parse(json);
            var page = new SearchPage<ChannelItem>
            {
                HasMore = root.GetNamedBoolean("has_more", false)
            };
            var array = root.GetNamedArray("results");
            for (uint i = 0; i < array.Count; i++)
            {
                var obj = array.GetObjectAt(i);
                string thumbnail = obj.GetNamedString("thumbnail", string.Empty);
                page.Items.Add(new ChannelItem
                {
                    Id = obj.GetNamedString("id", string.Empty),
                    Title = obj.GetNamedString("title", string.Empty),
                    Url = obj.GetNamedString("url", string.Empty),
                    Description = obj.GetNamedString("description", string.Empty),
                    Subtitle = obj.GetNamedString("description", string.Empty),
                    Cover = string.IsNullOrEmpty(thumbnail)
                        ? null
                        : new BitmapImage(GetThumbnailUri(thumbnail))
                });
            }
            return page;
        }

        public async Task<SearchPage<VideoItem>> GetChannelVideosAsync(string channelUrl, int offset, int limit)
        {
            string json = await _transport.GetStringAsync(
                "/api/channel?url=" + Uri.EscapeDataString(channelUrl)
                + "&offset=" + offset + "&limit=" + limit);
            return ParseVideos(json);
        }

        public async Task<string> CheckStatusAsync()
        {
            return await _transport.GetStringAsync("/api/status");
        }

        public Uri GetThumbnailUri(string thumbnailUrl)
        {
            if (string.IsNullOrEmpty(thumbnailUrl))
            {
                return null;
            }
            string uri = _settings.BaseAddress + "/api/thumb?url="
                + Uri.EscapeDataString(thumbnailUrl)
                + "&token=" + Uri.EscapeDataString(_settings.Token ?? string.Empty);
            if (_settings.LowDataMode)
            {
                uri += "&size=low";
            }
            return new Uri(uri);
        }

        public Uri GetPlaybackUri(string videoPageUrl, string quality)
        {
            string uri = _settings.BaseAddress + "/api/stream?url="
                + Uri.EscapeDataString(videoPageUrl)
                + "&token=" + Uri.EscapeDataString(_settings.Token ?? string.Empty);
            if (!string.IsNullOrEmpty(quality))
            {
                uri += "&quality=" + Uri.EscapeDataString(quality);
            }
            return new Uri(uri);
        }

        private SearchPage<VideoItem> ParseVideos(string json)
        {
            var root = JsonObject.Parse(json);
            var page = new SearchPage<VideoItem>
            {
                HasMore = root.GetNamedBoolean("has_more", false)
            };
            var array = root.GetNamedArray("results");
            for (uint i = 0; i < array.Count; i++)
            {
                var obj = array.GetObjectAt(i);
                string thumbnail = obj.GetNamedString("thumbnail", string.Empty);
                page.Items.Add(new VideoItem
                {
                    Id = obj.GetNamedString("id", string.Empty),
                    Title = obj.GetNamedString("title", string.Empty),
                    Channel = obj.GetNamedString("channel", string.Empty),
                    Url = obj.GetNamedString("url", string.Empty),
                    Duration = FormatDuration(obj.GetNamedNumber("duration", 0)),
                    Subtitle = obj.GetNamedString("channel", string.Empty),
                    ThumbnailUrl = thumbnail,
                    Cover = string.IsNullOrEmpty(thumbnail)
                        ? null
                        : new BitmapImage(GetThumbnailUri(thumbnail))
                });
            }
            return page;
        }

        private static string FormatDuration(double seconds)
        {
            int total = (int)seconds;
            return (total / 60).ToString() + ":" + (total % 60).ToString("00");
        }
    }
}
