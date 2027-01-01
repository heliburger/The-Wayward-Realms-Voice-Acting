using System;
using System.Collections.Generic;
using System.Net;
using System.Net.Sockets;
using System.Text;

namespace WaywardVoice
{
    /// <summary>Sends small JSON notes to the voice reader on this same computer.</summary>
    public static class Wire
    {
        public const int Port = 47823;
        private static readonly IPEndPoint Reader = new IPEndPoint(IPAddress.Loopback, Port);
        private static readonly object Gate = new object();
        private static UdpClient _udp;

        public static void Send(string kind, IDictionary<string, string> fields = null, IList<string> choices = null)
        {
            var sb = new StringBuilder("{\"kind\":");
            Quote(sb, kind);
            if (fields != null)
                foreach (var f in fields)
                {
                    sb.Append(',');
                    Quote(sb, f.Key);
                    sb.Append(':');
                    if (f.Value == null) sb.Append("null"); else Quote(sb, f.Value);
                }
            if (choices != null)
            {
                sb.Append(",\"choices\":[");
                for (int i = 0; i < choices.Count; i++)
                {
                    if (i > 0) sb.Append(',');
                    Quote(sb, choices[i] ?? "");
                }
                sb.Append(']');
            }
            byte[] data = Encoding.UTF8.GetBytes(sb.Append('}').ToString());
            lock (Gate)
            {
                for (int attempt = 0; attempt < 2; attempt++)
                {
                    try
                    {
                        if (_udp == null) _udp = new UdpClient(AddressFamily.InterNetwork);
                        _udp.Send(data, data.Length, Reader);
                        return;
                    }
                    catch (SocketException)
                    {
                        // The voice reader is not open. Start afresh and try once more.
                        if (_udp != null) _udp.Close();
                        _udp = null;
                    }
                }
            }
        }

        private static void Quote(StringBuilder sb, string s)
        {
            sb.Append('"');
            foreach (char c in s)
            {
                if (c == '"' || c == '\\') sb.Append('\\').Append(c);
                else if (c < ' ') sb.Append("\\u").Append(((int)c).ToString("x4"));
                else sb.Append(c);
            }
            sb.Append('"');
        }
    }
}
