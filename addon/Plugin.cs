using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Threading;
using BepInEx;
using BepInEx.Logging;
using UnityEngine;
using Wayward.NpcGeneration;
using WaywardRealms.EyjarWorld;

namespace WaywardVoice
{
    /// <summary>
    /// Listens for conversations and passes the words on. It only reads; it never changes the game.
    /// Everything is static so that it keeps working if the game clears out the loader's object.
    /// </summary>
    [BepInPlugin("wayward.voicereader", "Wayward Voice Reader", "1.1.0")]
    public class Plugin : BaseUnityPlugin
    {
        private static ManualLogSource _log;
        private static ConversationPanel _panel;
        private static NpcBody _speaker;
        private static readonly System.Reflection.FieldInfo MourningField = typeof(NpcAnimation).GetField("_mourning",
            System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic);
        private static Timer _pulse;

        private void Awake()
        {
            _log = Logger;
            NpcConversations.Began += OnBegan;
            _pulse = new Timer(_ => Wire.Send("here"), null, 0, 2000);
            _log.LogInfo("Ready. Conversations go to the Wayward Voice Reader.");
            OpenReader();
        }

        /// <summary>Opens the voice reader, unless it is open already, is not set up, or has been told not to.</summary>
        private static void OpenReader()
        {
            try
            {
                string home = Path.Combine(Paths.GameRootPath, "Voice Reader");
                string python = Path.Combine(home, ".venv", "Scripts", "pythonw.exe");
                if (!File.Exists(python) || !File.Exists(Path.Combine(home, ".venv", "ready2.txt"))
                    || File.Exists(Path.Combine(home, "data", "do not open with the game.txt"))) return;
                // The reader closes itself when this game closes, so Steam does not think the game is still running.
                using (Process.Start(new ProcessStartInfo(python, "-m wayward.app --with-game " + Process.GetCurrentProcess().Id)
                    { WorkingDirectory = home, UseShellExecute = false })) { }
            }
            catch (Exception e) { _log.LogWarning("The voice reader could not be opened: " + e.Message); }
        }

        // The game raises this just before the panel shows its first words.
        private static void OnBegan(NpcBody speaker)
        {
            try
            {
                _speaker = speaker;
                if (_panel != null && _panel.IsOpen) return;
                if (!ReferenceEquals(_panel, null))
                {
                    _panel.Changed -= OnChanged;
                    _panel.Closed -= OnClosed;
                    _panel = null;
                }
                foreach (var p in UnityEngine.Object.FindObjectsByType<ConversationPanel>(FindObjectsSortMode.None))
                    if (p.IsOpen) _panel = p;
                if (_panel == null)
                {
                    _log.LogWarning("A conversation began but its panel was not found.");
                    return;
                }
                _panel.Changed += OnChanged;
                _panel.Closed += OnClosed;
            }
            catch (Exception e) { _log.LogError(e); }
        }

        private static void OnClosed()
        {
            Wire.Send("end");
        }

        private static void OnChanged()
        {
            try
            {
                if (_panel == null || !_panel.IsOpen) return;
                var f = new Dictionary<string, string>
                {
                    ["id"] = _panel.SpeakerPerson.Value.ToString(),
                    ["name"] = _panel.SpeakerName,
                    ["text"] = _panel.SpokenLine ?? "",
                    ["notice"] = _panel.RewardNotice ?? "",
                };
                try { Describe(f); }
                catch (Exception e) { _log.LogWarning("No details for this person: " + e.Message); }
                try { Feelings(f); }
                catch (Exception e) { _log.LogWarning("No mood for this person: " + e.Message); }
                Wire.Send("line", f, Choices());
            }
            catch (Exception e) { _log.LogError(e); }
        }

        private static void Describe(Dictionary<string, string> f)
        {
            var world = WorldSimulationBootstrap.Current;
            PopulaceRecord person;
            if (world != null && world.Populace != null && world.Populace.TryGetRecord(_panel.SpeakerPerson, out person))
            {
                f["race"] = person.Race.ToString();
                f["sex"] = person.Sex.ToString();
                f["age"] = person.AgeBand.ToString();
            }
        }

        /// <summary>The game's own record of how this person feels, and whether they have lost someone this week.</summary>
        private static void Feelings(Dictionary<string, string> f)
        {
            var body = _speaker == null ? null : _speaker.GetComponent<NpcAnimation>();
            if (body != null && MourningField != null && (bool)MourningField.GetValue(body)) f["mourning"] = "yes";
            var world = WorldSimulationBootstrap.Current;
            if (world == null || world.MoodCauses == null) return;
            var mood = world.MoodCauses.Read(_panel.SpeakerPerson);
            f["feeling"] = mood.Feeling.ToString();
            f["strength"] = mood.Intensity.ToString("0", System.Globalization.CultureInfo.InvariantCulture);
            if (mood.HasCause) f["cause"] = mood.CauseKind.ToString();
        }

        private static List<string> Choices()
        {
            var list = new List<string>();
            var talk = _panel.Conversation;
            if (talk == null) return list;
            for (int i = 0; i < _panel.ShownCount; i++)
            {
                int at = _panel.OptionAt(i);
                string label = at >= 0 && at < talk.Choices.Count ? talk.Choices[at].Label : ConversationPanel.TradeLabel;
                list.Add((i + 1) + ". " + label);
            }
            foreach (var k in _panel.Keywords)
                if (!k.IsTold) list.Add("Ask about: " + k.Label);
            return list;
        }
    }
}
