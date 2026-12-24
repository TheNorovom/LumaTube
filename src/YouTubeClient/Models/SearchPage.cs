using System.Collections.Generic;

namespace YouTubeClient.Models
{
    public sealed class SearchPage<T>
    {
        public SearchPage()
        {
            Items = new List<T>();
        }

        public List<T> Items { get; set; }
        public bool HasMore { get; set; }
    }
}
