using System.Collections.Generic;
using Windows.UI.Xaml.Media.Imaging;

namespace YouTubeClient.Models
{
    public sealed class VideoInfo
    {
        public VideoInfo()
        {
            Related = new List<VideoItem>();
            Comments = new List<CommentItem>();
        }

        public string Id { get; set; }
        public string Title { get; set; }
        public string Channel { get; set; }
        public string ChannelUrl { get; set; }
        public string ChannelThumbnail { get; set; }
        public string ChannelAvatar { get; set; }
        public string SubscriberCount { get; set; }
        public long ViewCount { get; set; }
        public long LikeCount { get; set; }
        public string UploadDate { get; set; }
        public string Description { get; set; }
        public List<VideoItem> Related { get; set; }
        public List<CommentItem> Comments { get; set; }
    }

    public sealed class CommentItem
    {
        public string Id { get; set; }
        public string Author { get; set; }
        public string Text { get; set; }
        public string AuthorThumbnail { get; set; }
        public long LikeCount { get; set; }
        public string AvatarLetter { get; set; }
        public BitmapImage Cover { get; set; }
    }
}
