using System;
using System.ComponentModel;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

public static class LocalDartsJunction
{
    private const uint ReadReparsePoint = 0x000900a8;
    private const uint SetReparsePoint = 0x000900a4;
    private const uint MountPointTag = 0xa0000003;
    private const uint OpenReparsePoint = 0x00200000;
    private const uint BackupSemantics = 0x02000000;

    // An existing junction can be retargeted in one filesystem operation.
    // Opening the reparse point itself leaves the directory it points to alone.
    public static void Retarget(string current, string staged)
    {
        byte[] buffer = new byte[16 * 1024];
        uint size;
        using (SafeFileHandle source = Open(staged, 0))
        {
            if (!DeviceIoControl(source, ReadReparsePoint, null, 0, buffer,
                                 (uint)buffer.Length, out size, IntPtr.Zero))
                throw new Win32Exception(Marshal.GetLastWin32Error());
        }
        if (BitConverter.ToUInt32(buffer, 0) != MountPointTag)
            throw new InvalidOperationException("Expected an NTFS junction.");
        using (SafeFileHandle target = Open(current, 0x40000000))
        {
            uint ignored;
            if (!DeviceIoControl(target, SetReparsePoint, buffer, size, null, 0, out ignored, IntPtr.Zero))
                throw new Win32Exception(Marshal.GetLastWin32Error());
        }
    }

    private static SafeFileHandle Open(string path, uint access)
    {
        const uint shareAll = 7;
        const uint openExisting = 3;
        SafeFileHandle handle = CreateFile(path, access, shareAll, IntPtr.Zero, openExisting,
                                           OpenReparsePoint | BackupSemantics, IntPtr.Zero);
        if (handle.IsInvalid)
        {
            int error = Marshal.GetLastWin32Error();
            handle.Dispose();
            throw new Win32Exception(error);
        }
        return handle;
    }

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern SafeFileHandle CreateFile(string name, uint access, uint share, IntPtr security,
                                                     uint disposition, uint flags, IntPtr template);

    [DllImport("kernel32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool DeviceIoControl(SafeFileHandle handle, uint code, byte[] input, uint inputSize,
                                               [Out] byte[] output, uint outputSize, out uint bytes, IntPtr overlapped);
}
