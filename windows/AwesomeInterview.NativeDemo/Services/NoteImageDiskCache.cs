using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;

namespace AwesomeInterview.NativeDemo.Data;

internal sealed class NoteImageDiskCache(string? cacheRoot = null)
{
    string Folder => cacheRoot ?? Path.Combine(AppPaths.Root, "note-images-cache");
    static byte[] Key(string server, string owner, string url) =>
        SHA256.HashData(Encoding.UTF8.GetBytes(server + "\n" + owner + "\n" + url));
    string PathFor(byte[] key) => Path.Combine(Folder, Convert.ToHexString(key) + ".bin");

    internal bool TryRead(string server, string owner, string url, out byte[] bytes)
    {
        var key = Key(server, owner, url);
        try
        {
            bytes = ProtectedData.Unprotect(File.ReadAllBytes(PathFor(key)), key,
                DataProtectionScope.CurrentUser);
            return bytes.Length > 0;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or CryptographicException)
        {
            bytes = Array.Empty<byte>();
            return false;
        }
    }

    internal void Write(string server, string owner, string url, byte[] bytes)
    {
        var key = Key(server, owner, url);
        string path = PathFor(key);
        string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            Directory.CreateDirectory(Folder);
            try
            {
                File.WriteAllBytes(temp, ProtectedData.Protect(bytes, key, DataProtectionScope.CurrentUser));
                File.Move(temp, path, true);
            }
            finally
            {
                File.Delete(temp);
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or CryptographicException) { }
    }
}
