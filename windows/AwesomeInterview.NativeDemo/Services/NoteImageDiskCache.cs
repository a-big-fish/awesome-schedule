using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;

namespace AwesomeInterview.NativeDemo.Data;

// Cache note images under the configurable data root. Local uploads are written
// immediately; images from other devices are downloaded once and then reused.
internal static class NoteImageDiskCache
{
    static string Folder => Path.Combine(AppPaths.Root, "note-images-cache");
    static string PathFor(string url) => Path.Combine(Folder,
        Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(url))) + ".bin");

    internal static bool TryRead(string url, out byte[] bytes)
    {
        try
        {
            string path = PathFor(url);
            if (File.Exists(path)) { bytes = File.ReadAllBytes(path); return bytes.Length > 0; }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException) { }
        bytes = Array.Empty<byte>();
        return false;
    }

    internal static void Write(string url, byte[] bytes)
    {
        try
        {
            Directory.CreateDirectory(Folder);
            string path = PathFor(url);
            string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
            File.WriteAllBytes(temp, bytes);
            File.Move(temp, path, true);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException) { }
    }
}
