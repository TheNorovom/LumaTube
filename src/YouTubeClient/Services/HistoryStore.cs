using System;
using System.Collections.Generic;
using System.Globalization;
using System.Threading.Tasks;
using Windows.Data.Json;
using Windows.Storage;
using YouTubeClient.Models;

namespace YouTubeClient.Services
{
    public sealed class HistoryEntry
    {
        public string Id { get; set; }
        public string Title { get; set; }
        public string Channel { get; set; }
        public string Url { get; set; }
        public string Duration { get; set; }
        public string ThumbnailUrl { get; set; }
        public DateTime ViewedAt { get; set; }
    }

    public static class HistoryStore
    {
        private const int MaxEntries = 50;
        private const string FileName = "history.json";

        private static async Task<StorageFile> GetFileAsync()
        {
            return await ApplicationData.Current.LocalFolder.CreateFileAsync(
                FileName, CreationCollisionOption.OpenIfExists);
        }

        public static async Task<List<HistoryEntry>> LoadAsync()
        {
            var entries = new List<HistoryEntry>();
            try
            {
                var file = await GetFileAsync();
                if (file.Size == 0)
                {
                    return entries;
                }
                string json = await FileIO.ReadTextAsync(file);
                if (string.IsNullOrWhiteSpace(json))
                {
                    return entries;
                }
                var array = JsonArray.Parse(json);
                for (uint i = 0; i < array.Count; i++)
                {
                    var obj = array.GetObjectAt(i);
                    entries.Add(new HistoryEntry
                    {
                        Id = obj.GetNamedString("id", string.Empty),
                        Title = obj.GetNamedString("title", string.Empty),
                        Channel = obj.GetNamedString("channel", string.Empty),
                        Url = obj.GetNamedString("url", string.Empty),
                        Duration = obj.GetNamedString("duration", string.Empty),
                        ThumbnailUrl = obj.GetNamedString("thumbnail_url", string.Empty),
                        ViewedAt = DateTime.Parse(
                            obj.GetNamedString("viewed_at", string.Empty),
                            CultureInfo.InvariantCulture,
                            DateTimeStyles.RoundtripKind)
                    });
                }
            }
            catch
            {
            }
            return entries;
        }

        public static async Task SaveAsync(List<HistoryEntry> entries)
        {
            var array = new JsonArray();
            foreach (var entry in entries)
            {
                var obj = new JsonObject();
                obj.SetNamedValue("id", JsonValue.CreateStringValue(entry.Id ?? string.Empty));
                obj.SetNamedValue("title", JsonValue.CreateStringValue(entry.Title ?? string.Empty));
                obj.SetNamedValue("channel", JsonValue.CreateStringValue(entry.Channel ?? string.Empty));
                obj.SetNamedValue("url", JsonValue.CreateStringValue(entry.Url ?? string.Empty));
                obj.SetNamedValue("duration", JsonValue.CreateStringValue(entry.Duration ?? string.Empty));
                obj.SetNamedValue("thumbnail_url", JsonValue.CreateStringValue(entry.ThumbnailUrl ?? string.Empty));
                obj.SetNamedValue("viewed_at", JsonValue.CreateStringValue(
                    entry.ViewedAt.ToUniversalTime().ToString("o", CultureInfo.InvariantCulture)));
                array.Add(obj);
            }
            var file = await GetFileAsync();
            await FileIO.WriteTextAsync(file, array.Stringify());
        }

        public static async Task AddAsync(VideoItem item)
        {
            if (item == null)
            {
                return;
            }
            var entries = await LoadAsync();
            entries.RemoveAll(entry =>
                (!string.IsNullOrEmpty(item.Id) && entry.Id == item.Id) || entry.Url == item.Url);
            entries.Insert(0, new HistoryEntry
            {
                Id = item.Id,
                Title = item.Title,
                Channel = item.Channel,
                Url = item.Url,
                Duration = item.Duration,
                ThumbnailUrl = item.ThumbnailUrl,
                ViewedAt = DateTime.Now
            });
            if (entries.Count > MaxEntries)
            {
                entries = entries.GetRange(0, MaxEntries);
            }
            await SaveAsync(entries);
        }

        public static async Task ClearAsync()
        {
            var file = await GetFileAsync();
            await FileIO.WriteTextAsync(file, "[]");
        }
    }
}
