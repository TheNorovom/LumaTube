using Windows.UI.Xaml;
using Windows.UI.Xaml.Media;

namespace YouTubeClient.Services
{
    public static class VisualTree
    {
        public static T FindDescendant<T>(DependencyObject root) where T : DependencyObject
        {
            if (root == null)
            {
                return null;
            }
            int count = VisualTreeHelper.GetChildrenCount(root);
            for (int i = 0; i < count; i++)
            {
                DependencyObject child = VisualTreeHelper.GetChild(root, i);
                T typed = child as T;
                if (typed != null)
                {
                    return typed;
                }
                T nested = FindDescendant<T>(child);
                if (nested != null)
                {
                    return nested;
                }
            }
            return null;
        }
    }
}
