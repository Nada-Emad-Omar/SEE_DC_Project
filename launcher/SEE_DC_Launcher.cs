using System;
using System.Diagnostics;
using System.IO;
using System.Text;

namespace SeeDcLauncher
{
    internal class Program
    {
        private static string PlatformRoot;
        private static string Broker = "hivemq";
        private static string DefaultScenario = "sim_1w_demo_001";
        private static string MosquittoExe = @"C:\Program Files\mosquitto\mosquitto.exe";

        private static int Main(string[] args)
        {
            Console.OutputEncoding = Encoding.UTF8;
            PlatformRoot = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\', '/');

            if (!File.Exists(Path.Combine(PlatformRoot, "pyproject.toml")))
            {
                string parent = Directory.GetParent(PlatformRoot) != null ? Directory.GetParent(PlatformRoot).FullName : PlatformRoot;
                if (File.Exists(Path.Combine(parent, "pyproject.toml")))
                {
                    PlatformRoot = parent;
                }
            }

            if (args.Length > 0)
            {
                string cmd = args[0].ToLowerInvariant();
                if (cmd == "--help" || cmd == "-h")
                {
                    PrintHelp();
                    return 0;
                }
                if (cmd == "--status")
                {
                    ShowStatus();
                    return 0;
                }
                if (cmd == "--test")
                {
                    return RunInline("uv", "run pytest -v");
                }
                if (cmd == "--local")
                {
                    Broker = "local";
                }
            }

            while (true)
            {
                PrintBanner();
                Console.WriteLine("  [1] Start SEE DC (HiveMQ + Grafana + API + AI Pipeline)");
                Console.WriteLine("  [2] Send Quick Test Data (12 ticks via HiveMQ)");
                Console.WriteLine("  [3] Send Full 7-Day Demo (2,016 ticks via HiveMQ)");
                Console.WriteLine("  [4] Run Offline 7-Day Demo (no MQTT / no DB)");
                Console.WriteLine("  [5] Check Status & Run Tests");
                Console.WriteLine("  [0] Exit");
                Console.WriteLine();
                Console.Write("Select [0-5, default 1]: ");

                string choice = (Console.ReadLine() ?? "").Trim();
                if (choice.Length == 0) choice = "1";
                Console.WriteLine();

                switch (choice)
                {
                    case "1":
                        StartHiveMQLiveStack();
                        Pause();
                        break;
                    case "2":
                        PublishScenario(12, 0.2);
                        Pause();
                        break;
                    case "3":
                        PublishScenario(0, 0.05);
                        Pause();
                        break;
                    case "4":
                        string jsonl = @"scenario_generator\scenarios\" + DefaultScenario + ".jsonl";
                        RunInline("uv", "run python -m pipeline.orchestrator --scenario-id " + DefaultScenario + " --offline-jsonl \"" + jsonl + "\"");
                        Pause();
                        break;
                    case "5":
                        ShowStatus();
                        Console.WriteLine();
                        RunInline("uv", "run pytest -v");
                        Pause();
                        break;
                    case "0":
                        Console.WriteLine("Goodbye! (Close the service windows when you're done.)");
                        return 0;
                    default:
                        Console.ForegroundColor = ConsoleColor.Yellow;
                        Console.WriteLine("Please enter 0 to 5.");
                        Console.ResetColor();
                        Pause();
                        break;
                }
            }
        }

        private static void PrintBanner()
        {
            Console.Clear();
            Console.ForegroundColor = ConsoleColor.Cyan;
            Console.WriteLine("===========================================================");
            Console.WriteLine("   SEE DC Digital Twin Platform");
            Console.WriteLine("   MQTT: " + (Broker == "hivemq" ? "HiveMQ WSS (mqtt-dashboard.com:8884)" : "Local Mosquitto (127.0.0.1:1883)"));
            Console.WriteLine("   Grafana: http://127.0.0.1:3000 (no login required)");
            Console.WriteLine("===========================================================");
            Console.ResetColor();
            Console.WriteLine();
        }

        private static void PrintHelp()
        {
            Console.WriteLine("SEE_DC_Platform.exe");
            Console.WriteLine("  (no args)  Open simple HiveMQ launcher menu");
            Console.WriteLine("  --local    Use Local Mosquitto (127.0.0.1:1883) instead of HiveMQ");
            Console.WriteLine("  --status   Check readiness");
            Console.WriteLine("  --test     Run pytest suite");
        }

        private static void StartHiveMQLiveStack()
        {
            if (Broker == "local") EnsureLocalMosquitto();

            StartInNewWindow("SEE DC - MQTT Subscriber (" + Broker + ")",
                "uv run python -m backend.mqtt_subscriber --broker " + Broker);

            StartInNewWindow("SEE DC - FastAPI (127.0.0.1:8000)",
                "uv run uvicorn backend.api.main:app --host 127.0.0.1 --port 8000");

            StartGrafanaWindow(true);

            StartInNewWindow("SEE DC - AI Pipeline (" + DefaultScenario + ")",
                "uv run python -m pipeline.orchestrator --poll --scenario-id " + DefaultScenario + " --interval 15");

            Console.WriteLine();
            Console.ForegroundColor = ConsoleColor.Green;
            Console.WriteLine("All services started! Grafana will open automatically (no login needed).");
            Console.WriteLine("Tip: Return here and press [2] to send 12 test ticks if dashboards look empty.");
            Console.ResetColor();
        }

        private static void PublishScenario(int limit, double interval)
        {
            if (Broker == "local") EnsureLocalMosquitto();
            string path = @"scenario_generator\scenarios\" + DefaultScenario + ".jsonl";
            string args = "run python -m mqtt.publisher --file \"" + path + "\" --broker " + Broker + " --limit " + limit + " --interval " + interval;
            RunInline("uv", args);
        }

        private static void EnsureLocalMosquitto()
        {
            if (Process.GetProcessesByName("mosquitto").Length > 0) return;
            if (!File.Exists(MosquittoExe)) return;
            string conf = Path.Combine(PlatformRoot, @"mqtt\configuration\mosquitto_local.conf");
            StartInNewWindow("SEE DC - Local Mosquitto",
                "\"" + MosquittoExe + "\" -c \"" + conf + "\" -v");
            System.Threading.Thread.Sleep(1500);
        }

        private static bool HasGrafana()
        {
            string tools = Path.Combine(PlatformRoot, "tools");
            if (!Directory.Exists(tools)) return false;
            try
            {
                foreach (string f in Directory.GetFiles(tools, "grafana*.exe", SearchOption.AllDirectories))
                {
                    if (f.EndsWith(@"\bin\grafana.exe", StringComparison.OrdinalIgnoreCase) ||
                        f.EndsWith(@"\bin\grafana-server.exe", StringComparison.OrdinalIgnoreCase))
                    {
                        return true;
                    }
                }
            }
            catch { }
            return false;
        }

        private static void StartGrafanaWindow(bool openBrowser)
        {
            if (!HasGrafana())
            {
                Console.ForegroundColor = ConsoleColor.Yellow;
                Console.WriteLine("Grafana not found under tools\\. Run grafana\\install_grafana.ps1 first.");
                Console.ResetColor();
                return;
            }
            string script = Path.Combine(PlatformRoot, @"grafana\start_grafana.ps1");
            string flag = openBrowser ? " -OpenBrowser" : "";
            StartInNewWindow("SEE DC - Grafana (http://127.0.0.1:3000)",
                "powershell -NoExit -ExecutionPolicy Bypass -File \"" + script + "\"" + flag);
        }

        private static void ShowStatus()
        {
            Console.ForegroundColor = ConsoleColor.Cyan;
            Console.WriteLine("--- SEE DC Readiness Check ---");
            Console.ResetColor();
            CheckLine("uv.lock & pyproject.toml", File.Exists(Path.Combine(PlatformRoot, "uv.lock")));
            CheckLine(".venv Python 3.12", File.Exists(Path.Combine(PlatformRoot, @".venv\Scripts\python.exe")));
            bool hasEnv = File.Exists(Path.Combine(PlatformRoot, ".env")) ||
                          File.Exists(Path.Combine(Directory.GetParent(PlatformRoot).FullName, @"iot_db\.env"));
            CheckLine("Credentials (.env or iot_db/.env)", hasEnv);
            CheckLine("Model 1 Hotspot artifact", File.Exists(Path.Combine(PlatformRoot, @"models\hotspot_detection\artifacts\model1_hotspot_bundle.joblib")));
            CheckLine("7-day demo scenario JSONL", File.Exists(Path.Combine(PlatformRoot, @"scenario_generator\scenarios\" + DefaultScenario + ".jsonl")));
            CheckLine("Portable Grafana OSS 11.4.0", HasGrafana());
            CheckLine("Grafana dashboards JSON", File.Exists(Path.Combine(PlatformRoot, @"grafana\dashboards\see_dc_live_monitoring.json")));
            Console.WriteLine("------------------------------");
        }

        private static void CheckLine(string label, bool ok)
        {
            Console.ForegroundColor = ok ? ConsoleColor.Green : ConsoleColor.Yellow;
            string tag = ok ? "[OK]   " : "[MISS] ";
            Console.ResetColor();
            Console.WriteLine("  " + tag + label);
        }

        private static void StartInNewWindow(string title, string cmdLine)
        {
            Console.ForegroundColor = ConsoleColor.Green;
            Console.WriteLine("Starting: " + title);
            Console.ResetColor();
            ProcessStartInfo psi = new ProcessStartInfo
            {
                FileName = "cmd.exe",
                Arguments = "/k title " + title + " && cd /d \"" + PlatformRoot + "\" && " + cmdLine,
                WorkingDirectory = PlatformRoot,
                UseShellExecute = true,
            };
            Process.Start(psi);
        }

        private static int RunInline(string fileName, string arguments)
        {
            ProcessStartInfo psi = new ProcessStartInfo
            {
                FileName = fileName,
                Arguments = arguments,
                WorkingDirectory = PlatformRoot,
                UseShellExecute = false,
            };
            using (Process p = Process.Start(psi))
            {
                p.WaitForExit();
                return p.ExitCode;
            }
        }

        private static void Pause()
        {
            Console.WriteLine();
            Console.Write("Press Enter to return to menu...");
            Console.ReadLine();
        }
    }
}
