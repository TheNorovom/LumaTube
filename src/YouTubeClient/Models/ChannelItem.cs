using Windows.UI.Xaml.Media.Imaging;

namespace YouTubeClient.Models
{
    public sealed class ChannelItem
    {
        public string Id { get; set; }
        public string Title { get; set; }
        public string Url { get; set; }
        public string Description { get; set; }
        public string Subtitle { get; set; }
        public string ThumbnailUrl { get; set; }
        public long Followers { get; set; }
        public string SubscriberCount { get; set; }
        public string VideoCount { get; set; }
        public BitmapImage Cover { get; set; }
    }
}
