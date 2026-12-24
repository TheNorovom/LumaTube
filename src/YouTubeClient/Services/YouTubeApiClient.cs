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
            _transport = new AppNetworkTransport(settings)
            {
                Timeout = TimeSpan.FromSeconds(60)
            };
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
                page.Items.Add(CreateChannelItem(array.GetObjectAt(i)));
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

        public async Task<VideoInfo> GetVideoInfoAsync(string url)
        {
            string json = await _transport.GetStringAsync("/api/info?url=" + Uri.EscapeDataString(url));
            var root = JsonObject.Parse(json);
            string channelAvatar = root.GetNamedString("channel_avatar", string.Empty);
            if (string.IsNullOrEmpty(channelAvatar))
            {
                channelAvatar = root.GetNamedString("channel_thumbnail", string.Empty);
            }
            var info = new VideoInfo
            {
                Id = root.GetNamedString("id", string.Empty),
                Title = root.GetNamedString("title", string.Empty),
                Channel = root.GetNamedString("channel", string.Empty),
                ChannelUrl = root.GetNamedString("channel_url", string.Empty),
                ChannelThumbnail = channelAvatar,
                ChannelAvatar = channelAvatar,
                SubscriberCount = root.GetNamedString("subscriber_count", string.Empty),
                ViewCount = (long)root.GetNamedNumber("view_count", 0),
                LikeCount = (long)root.GetNamedNumber("like_count", 0),
                UploadDate = root.GetNamedString("upload_date", string.Empty),
                Description = root.GetNamedString("description", string.Empty)
            };
            var related = root.GetNamedArray("related");
            for (uint i = 0; i < related.Count; i++)
            {
                info.Related.Add(CreateVideoItem(related.GetObjectAt(i)));
            }
            var comments = root.GetNamedArray("comments");
            for (uint i = 0; i < comments.Count; i++)
            {
                var obj = comments.GetObjectAt(i);
                string author = obj.GetNamedString("author", string.Empty);
                string text = obj.GetNamedString("text", string.Empty);
                string avatar = obj.GetNamedString("author_thumbnail", string.Empty);
                string id = obj.GetNamedString("id", string.Empty);
                if (string.IsNullOrEmpty(id))
                {
                    id = author + "|" + text + "|" + i;
                }
                info.Comments.Add(new CommentItem
                {
                    Id = id,
                    Author = author,
                    Text = text,
                    AuthorThumbnail = avatar,
                    LikeCount = (long)obj.GetNamedNumber("like_count", 0),
                    AvatarLetter = string.IsNullOrEmpty(author) ? "?" : author.Substring(0, 1).ToUpperInvariant(),
                    Cover = string.IsNullOrEmpty(avatar)
                        ? null
                        : new BitmapImage(GetThumbnailUri(avatar, true))
                });
            }
            return info;
        }

        public async Task<ChannelItem> GetChannelInfoAsync(string channelUrl)
        {
            string json = await _transport.GetStringAsync(
                "/api/channel/info?url=" + Uri.EscapeDataString(channelUrl));
            return CreateChannelItem(JsonObject.Parse(json));
        }

        public async Task<string> CheckStatusAsync()
        {
            return await _transport.GetStringAsync("/api/status");
        }

        public async Task<AccountStatus> GetAccountStatusAsync()
        {
            string json = await _transport.GetStringAsync("/api/account/status");
            return ParseAccountStatus(json);
        }

        public async Task<AccountStatus> SaveCookiesAsync(string cookies)
        {
            string json = await _transport.PostStringAsync("/api/account/cookies", cookies);
            return ParseAccountStatus(json);
        }

        public async Task<AccountStatus> DeleteCookiesAsync()
        {
            string json = await _transport.DeleteAsync("/api/account/cookies");
            return ParseAccountStatus(json);
        }

        public Uri GetThumbnailUri(string thumbnailUrl, bool square = false)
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
            if (square)
            {
                uri += "&square=1";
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

        private AccountStatus ParseAccountStatus(string json)
        {
            var root = JsonObject.Parse(json);
            return new AccountStatus
            {
                Authenticated = root.GetNamedBoolean("authenticated", false),
                CookiesPath = root.GetNamedString("cookies_path", string.Empty)
            };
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
                page.Items.Add(CreateVideoItem(array.GetObjectAt(i)));
            }
            return page;
        }

        private VideoItem CreateVideoItem(JsonObject obj)
        {
            string thumbnail = obj.GetNamedString("thumbnail", string.Empty);
            string channel = obj.GetNamedString("channel", string.Empty);
            long viewCount = (long)obj.GetNamedNumber("view_count", 0);
            string uploadDate = obj.GetNamedString("upload_date", string.Empty);
            string channelAvatar = obj.GetNamedString("channel_avatar", string.Empty);
            if (string.IsNullOrEmpty(channelAvatar))
            {
                channelAvatar = obj.GetNamedString("channel_thumbnail", string.Empty);
            }
            string meta = viewCount > 0 ? viewCount + " просмотров" : string.Empty;
            if (!string.IsNullOrEmpty(uploadDate))
            {
                meta = string.IsNullOrEmpty(meta) ? uploadDate : meta + " • " + uploadDate;
            }
            return new VideoItem
            {
                Id = obj.GetNamedString("id", string.Empty),
                Title = obj.GetNamedString("title", string.Empty),
                Channel = channel,
                ChannelUrl = obj.GetNamedString("channel_url", string.Empty),
                ChannelAvatar = channelAvatar,
                Subtitle = channel,
                Meta = meta,
                ViewCount = viewCount,
                UploadDate = uploadDate,
                Url = obj.GetNamedString("url", string.Empty),
                Duration = FormatDuration(obj.GetNamedNumber("duration", 0)),
                ThumbnailUrl = thumbnail,
                Cover = string.IsNullOrEmpty(thumbnail)
                    ? null
                    : new BitmapImage(GetThumbnailUri(thumbnail, true))
            };
        }

        private ChannelItem CreateChannelItem(JsonObject obj)
        {
            string thumbnail = obj.GetNamedString("thumbnail", string.Empty);
            if (string.IsNullOrEmpty(thumbnail))
            {
                thumbnail = obj.GetNamedString("avatar", string.Empty);
            }
            string description = obj.GetNamedString("description", string.Empty);
            string title = obj.GetNamedString("title", string.Empty);
            return new ChannelItem
            {
                Id = obj.GetNamedString("id", string.Empty),
                Title = title,
                Url = obj.GetNamedString("url", string.Empty),
                Description = description,
                Subtitle = string.IsNullOrEmpty(description) ? title : description,
                ThumbnailUrl = thumbnail,
                Followers = (long)obj.GetNamedNumber("followers", 0),
                SubscriberCount = obj.GetNamedString("subscriber_count", string.Empty),
                VideoCount = obj.GetNamedString("video_count", string.Empty),
                Cover = string.IsNullOrEmpty(thumbnail)
                    ? null
                    : new BitmapImage(GetThumbnailUri(thumbnail))
            };
        }

        private static string FormatDuration(double seconds)
        {
            int total = (int)seconds;
            return (total / 60).ToString() + ":" + (total % 60).ToString("00");
        }
    }
}
