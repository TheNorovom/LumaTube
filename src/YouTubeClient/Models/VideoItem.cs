using Windows.UI.Xaml.Media.Imaging;

namespace YouTubeClient.Models
{
    public sealed class VideoItem
    {
        public string Id { get; set; }
        public string Title { get; set; }
        public string Channel { get; set; }
        public string ChannelUrl { get; set; }
        public string ChannelAvatar { get; set; }
        public string Url { get; set; }
        public string Duration { get; set; }
        public string Subtitle { get; set; }
        public string Meta { get; set; }
        public long ViewCount { get; set; }
        public string UploadDate { get; set; }
        public string ThumbnailUrl { get; set; }
        public BitmapImage Cover { get; set; }
    }
}
