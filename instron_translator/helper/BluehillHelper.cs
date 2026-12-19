// BluehillHelper.cs: instront's link to Bluehill Universal, through its API (Bluehill.API.dll, x86, .NET Framework
// 4.7.2, WCF over net.pipe). It runs in the desktop session where Bluehill runs (the API attaches to the running
// Bluehill of that session only), started by instront's bridge, and answers one JSON request per line on stdin with
// one JSON answer per line on stdout:
//
//   {"id": 7, "op": "status", "args": {...}}   ->   {"id": 7, "ok": true, "result": {...}}
//                                                    {"id": 7, "ok": false, "error": "...", "api_error": "SampleNotOpen"}
//
// Diagnostics go to stderr. Ops: hello, connect, status, read, results, units, create_sample, continue_sample,
// save_sample, get_params, set_params, list_items, balance, quit.
// It never answers Bluehill's dialogs (they stay for the operator) and never handles its status log; it records
// both, with the state changes, for `status`.
//
// Built on the instrument PC by instront (`instront helper build`) with the .NET Framework's own compiler, which is
// C# 5: no string interpolation, no ?. operator, no nameof. Usage: BluehillHelper.exe <folder of Bluehill.API.dll>
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.ServiceModel;
using System.Text;
using System.Web.Script.Serialization;
using Instron.Bluehill.API.BluehillAPI.Enums;
using Instron.Bluehill.API.BluehillAPI.Helpers;
using Instron.Bluehill.API.BluehillAPI.Interfaces;

namespace Instront
{
    public static class Program
    {
        public const string Version = "4";           // the helper's protocol; instront rebuilds it when this file changes
        internal static string ApiDir;

        public static int Main(string[] argv)
        {
            ApiDir = argv.Length > 0 ? argv[0] : Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
                "Instron\\Bluehill Universal\\bin");
            AppDomain.CurrentDomain.AssemblyResolve += Resolve;
            Console.InputEncoding = new UTF8Encoding(false);
            Console.OutputEncoding = new UTF8Encoding(false);
            return Serve();          // a method of its own: the Bluehill types load after Resolve is in place
        }

        static Assembly Resolve(object sender, ResolveEventArgs e)
        {
            string path = Path.Combine(ApiDir, new AssemblyName(e.Name).Name + ".dll");
            return File.Exists(path) ? Assembly.LoadFrom(path) : null;
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        static int Serve()
        {
            var json = new JavaScriptSerializer();
            json.MaxJsonLength = int.MaxValue;
            var link = new Link();
            string line;
            while ((line = Console.In.ReadLine()) != null)
            {
                if (line.Trim().Length == 0)
                    continue;
                object id = null;
                var answer = new Dictionary<string, object>();
                try
                {
                    var req = json.Deserialize<Dictionary<string, object>>(line);
                    req.TryGetValue("id", out id);
                    object op, args;
                    req.TryGetValue("op", out op);
                    req.TryGetValue("args", out args);
                    if ((op as string) == "quit")
                    {
                        link.Close();
                        Write(json, Answer(id, true, null));
                        return 0;
                    }
                    answer = Answer(id, true, link.Do((string)op, args as Dictionary<string, object>
                                                                ?? new Dictionary<string, object>()));
                }
                catch (Exception ex)
                {
                    answer = Answer(id, false, null);
                    Describe(ex, answer, link);
                }
                Write(json, answer);
            }
            link.Close();
            return 0;
        }

        static Dictionary<string, object> Answer(object id, bool ok, object result)
        {
            var d = new Dictionary<string, object>();
            d["id"] = id;
            d["ok"] = ok;
            if (ok)
                d["result"] = result;
            return d;
        }

        // Bluehill's own words for a failure: a FaultException's text is only .NET's "See the Detail property for
        // exception details"; Bluehill's error and message are in its Detail (2026-12-12, the strains at the PC).
        public static string Text(Exception ex, out string code)
        {
            code = null;
            var fault = ex as FaultException<BluehillServiceFault>;
            if (fault == null)
                fault = ex.GetBaseException() as FaultException<BluehillServiceFault>;
            if (fault == null && ex is AggregateException)
                foreach (var inner in ((AggregateException)ex).Flatten().InnerExceptions)
                    if ((fault = inner as FaultException<BluehillServiceFault>) != null)
                        break;
            if (fault != null && fault.Detail != null)
            {
                code = fault.Detail.APIError.ToString();
                return "Bluehill: " + fault.Detail.APIError + ": " + fault.Detail.Message;
            }
            var api = ex as ApiError;
            if (api != null)
            {
                code = api.Code;
                return api.Message;
            }
            Exception b = ex.GetBaseException();
            return b.GetType().Name + ": " + b.Message;
        }

        static void Describe(Exception ex, Dictionary<string, object> answer, Link link)
        {
            string code;
            string text = Text(ex, out code);
            if (ex is FaultException || ex.GetBaseException() is FaultException || ex is ApiError)
            {
                if (code != null)
                    answer["api_error"] = code;
                answer["error"] = text;
                return;
            }
            Exception b = ex.GetBaseException();
            answer["error"] = text;
            if (b is CommunicationException || b is TimeoutException || b is ObjectDisposedException)
            {
                answer["disconnected"] = true;   // Bluehill closed, or the channel faulted: the next op attaches again
                link.Drop();
            }
        }

        static void Write(JavaScriptSerializer json, Dictionary<string, object> answer)
        {
            Console.Out.WriteLine(json.Serialize(answer));
            Console.Out.Flush();
        }
    }

    public class ApiError : Exception
    {
        public readonly string Code;
        public ApiError(string code, string message) : base(message) { Code = code; }
    }

    [CallbackBehavior(UseSynchronizationContext = false, ConcurrencyMode = ConcurrencyMode.Multiple)]
    public sealed class Events : ICallback
    {
        readonly object _gate = new object();
        readonly List<Dictionary<string, object>> _log = new List<Dictionary<string, object>>();
        public volatile bool Closing;
        // The dialog Bluehill shows now: from its OnBluehillDialog until Bluehill's next state change or its closing.
        // Bluehill says when a dialog opens, never when it closes; at the PC (planning.md 6.5, 2026-12-14) a save
        // prompt answered by the operator was followed by SampleClosed and BluehillHome. A prompt answered without a
        // change of state (Cancel?) would stay "open" here until the next one: TESTING.md R8 checks it.
        Dictionary<string, object> _open;

        void Note(string what, string text)
        {
            var e = new Dictionary<string, object>();
            e["t"] = DateTime.UtcNow.ToString("o", CultureInfo.InvariantCulture);
            e["event"] = what;
            e["text"] = text;
            lock (_gate)
            {
                _log.Add(e);
                if (_log.Count > 200)
                    _log.RemoveAt(0);
            }
        }

        public List<Dictionary<string, object>> Recent(int n)
        {
            lock (_gate)
            {
                int k = Math.Max(0, _log.Count - n);
                return _log.GetRange(k, _log.Count - k);
            }
        }

        public Dictionary<string, object> OpenDialog()
        {
            lock (_gate)
                return _open == null ? null : new Dictionary<string, object>(_open);
        }

        void Shut()
        {
            lock (_gate)
                _open = null;
        }

        public void OnBluehillClosing() { Closing = true; Shut(); Note("closing", "Bluehill is closing"); }

        public void OnStateChanged(EnumBluehillState state)
        {
            Shut();
            Note("state", state.ToString());
        }

        public EnumMessageDiagResult OnBluehillDialog(EnumMessageID messageID, string prompt,
                                                      EnumMessageDiagResult defaultResponse)
        {
            Note("dialog", messageID + ": " + prompt);
            var d = new Dictionary<string, object>();
            d["t"] = DateTime.UtcNow.ToString("o", CultureInfo.InvariantCulture);
            d["id"] = messageID.ToString();
            d["text"] = messageID + ": " + prompt;
            lock (_gate)
                _open = d;
            return EnumMessageDiagResult.None;      // the dialog stays on Bluehill's screen for the operator
        }

        public bool OnStatusLogEvent(int statusCode, string statusMessage)
        {
            Note("status_log", statusCode + ": " + statusMessage);
            return false;                           // Bluehill shows it as usual
        }
    }

    public sealed class Link
    {
        APIConnectionHelper _helper;
        IBluehillAPIService _api;
        Events _events = new Events();
        DateTime _since;

        public object Do(string op, Dictionary<string, object> a)
        {
            switch (op)
            {
                case "hello": return Hello();
                case "connect": Api(Int(a, "timeout_s", 12)); return Hello();
                case "status": return Status(a);
                case "read": return Read(a);
                case "results": return Results(a);
                case "units": return new List<string>(Enum.GetNames(typeof(EnumUnits)));
                case "create_sample": return SampleFile(a, true);
                case "continue_sample": return SampleFile(a, false);
                case "save_sample": return SaveSample(a);
                case "get_params": return Params(a, false);
                case "set_params": return Params(a, true);
                case "list_items": return ListItems(a);
                case "balance": return Balance(a);
                default: throw new ApiError("UnknownOp", "unknown op " + op + ": hello, connect, status, read, results, " +
                                            "units, create_sample, continue_sample, save_sample, get_params, " +
                                            "set_params, list_items, balance, quit");
            }
        }

        static int Int(Dictionary<string, object> a, string k, int dflt)
        {
            object v;
            return a.TryGetValue(k, out v) && v != null ? Convert.ToInt32(v, CultureInfo.InvariantCulture) : dflt;
        }

        static bool Bool(Dictionary<string, object> a, string k, bool dflt)
        {
            object v;
            return a.TryGetValue(k, out v) && v is bool ? (bool)v : dflt;
        }

        // One scan of Bluehill processes in this and other Windows sessions, disposing every native Process handle.
        static void ScanBluehill(out List<object> herePids, out List<object> elsewhere)
        {
            int mine = Process.GetCurrentProcess().SessionId;
            herePids = new List<object>();
            elsewhere = new List<object>();
            Process[] procs = Process.GetProcessesByName("Bluehill");
            try
            {
                foreach (var p in procs)
                {
                    int sid = p.SessionId;
                    if (sid == mine)
                        herePids.Add(p.Id);
                    else
                    {
                        var d = new Dictionary<string, object>();
                        d["pid"] = p.Id;
                        d["session"] = sid;
                        elsewhere.Add(d);
                    }
                }
            }
            finally
            {
                foreach (var p in procs)
                    p.Dispose();
            }
        }

        Dictionary<string, object> Hello()
        {
            var d = new Dictionary<string, object>();
            d["helper"] = Program.Version;
            d["api_dir"] = Program.ApiDir;
            try
            {
                d["api_assembly"] = typeof(APIConnectionHelper).Assembly.GetName().Version.ToString();
            }
            catch (Exception ex)
            {
                d["api_assembly"] = null;
                d["api_assembly_error"] = ex.GetBaseException().Message;
            }
            List<object> pids;
            List<object> elsewhere;
            ScanBluehill(out pids, out elsewhere);
            d["bluehill_pids"] = pids;
            d["bluehill_elsewhere"] = elsewhere;
            d["session"] = Process.GetCurrentProcess().SessionId;
            d["x86"] = IntPtr.Size == 4;
            d["connected"] = _api != null;
            if (_api != null)
                d["connected_since"] = _since.ToString("o", CultureInfo.InvariantCulture);
            return d;
        }

        public void Drop()
        {
            try { if (_helper != null) _helper.Dispose(); } catch (Exception) { }
            _helper = null;
            _api = null;
        }

        public void Close() { Drop(); }

        IBluehillAPIService Api(int timeoutS)
        {
            if (_api != null && _events.Closing)
                Drop();                             // Bluehill closed since: attach to the new one
            if (_api != null)
                return _api;
            List<object> herePids;
            List<object> otherProcs;
            ScanBluehill(out herePids, out otherProcs);
            if (herePids.Count == 0)
            {
                var elsewhere = new List<string>();
                foreach (Dictionary<string, object> e in otherProcs)
                    elsewhere.Add(e["session"].ToString());
                if (elsewhere.Count > 0)
                    throw new ApiError("BluehillInOtherSession", "Bluehill runs in another Windows session (" +
                                       string.Join(", ", elsewhere.ToArray()) + "; this is session " +
                                       Process.GetCurrentProcess().SessionId + "): run instront's bridge or probe " +
                                       "in the session where Bluehill is open (its own desktop, not another log-in " +
                                       "or Remote Desktop session)");
                throw new ApiError("BluehillNotRunning",
                                   "Bluehill is not running in this desktop session: open Bluehill Universal at the PC");
            }
            _events = new Events();
            _helper = new APIConnectionHelper();
            IBluehillAPIService api;
            try
            {
                api = _helper.EstablishConnection(_events, timeoutS).GetAwaiter().GetResult();
            }
            catch (Exception ex)
            {
                if (!(ex.GetBaseException() is TimeoutException))
                    throw;
                Drop();     // Bluehill takes one API client at a time (planning.md P3, 2026-12-12)
                throw new ApiError("APIConnectTimeout", "Bluehill did not accept a connection within " + timeoutS +
                                   " s: it may still be starting, or another API client holds its one connection " +
                                   "(the instront bridge, in the session window, or another program)");
            }
            if (api == null)
            {
                Drop();
                throw new ApiError("APIFailedToConnect", "the Bluehill API returned no connection");
            }
            var channel = api as IContextChannel;
            if (channel != null)
                channel.OperationTimeout = TimeSpan.FromSeconds(30);
            _api = api;
            _since = DateTime.UtcNow;
            return _api;
        }

        static bool SampleOpen(EnumBluehillState s)
        {
            return !(s == EnumBluehillState.BluehillStarting || s == EnumBluehillState.BluehillHome ||
                     s == EnumBluehillState.BluehillClosing || s == EnumBluehillState.SampleClosed ||
                     s == EnumBluehillState.SecurityLogInRequest);
        }

        static Dictionary<string, object> Channel(MeasurementInfo m)
        {
            var d = new Dictionary<string, object>();
            d["name"] = m.MeasurementName;
            d["unit"] = m.CurrentUnit.ToString();
            d["type"] = m.MeasurementType.ToString();
            d["channel"] = m.ChannelID;
            return d;
        }

        Dictionary<string, object> Status(Dictionary<string, object> a)
        {
            var api = Api(Int(a, "timeout_s", 12));
            bool brief = Bool(a, "brief", false);
            var d = brief ? new Dictionary<string, object>() : Hello();
            if (brief)
            {
                d["helper"] = Program.Version;
                d["connected"] = true;
            }
            var state = api.GetCurrentState();
            d["state"] = state.ToString();
            d["sample_open"] = SampleOpen(state);
            if (!brief)
            {
                d["locked"] = Try(delegate { return (object)api.GetActivityLockedState(); });
                d["security"] = Try(delegate { return (object)api.GetSecurityEnabledState(); });
                d["user"] = Try(delegate { return (object)api.GetCurrentUser(); });
            }
            if (SampleOpen(state))
            {
                d["tested"] = Try(delegate { return (object)api.GetNumberOfTestedSpecimens(); });
                if (!brief)
                    d["specimen_under_test"] = Try(delegate { return (object)api.GetSpecimenUnderTest(); });
            }
            HashSet<string> filter = null;
            object chArg;
            if (a.TryGetValue("channels", out chArg) && chArg is IEnumerable && !(chArg is string))
            {
                var set = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                foreach (var x in (IEnumerable)chArg)
                    set.Add(Convert.ToString(x, CultureInfo.InvariantCulture));
                if (set.Count > 0)
                    filter = set;
            }
            bool readValues = Bool(a, "values", true);
            var channels = new List<object>();
            var physical = api.GetAvailablePhysicalMeasurementsInfo();
            if (physical != null)
                foreach (var m in physical)
                {
                    if (filter != null && !filter.Contains(m.MeasurementName))
                        continue;
                    var c = Channel(m);
                    if (readValues)
                    {
                        try
                        {
                            c["value"] = Num(api.GetMeasurementData(m.MeasurementName, m.CurrentUnit)
                                                .GetAwaiter().GetResult());
                        }
                        catch (FaultException ex)
                        {
                            // this channel cannot be read now (e.g. unreachable video extensometer): the others are
                            // still read; a broken WCF connection is not caught here so Describe() drops it
                            string code;
                            c["value"] = null;
                            c["error"] = Program.Text(ex, out code);
                        }
                    }
                    channels.Add(c);
                }
            d["channels"] = channels;
            if (!brief && Bool(a, "all_measurements", false))
            {
                var all = new List<object>();
                var every = api.GetAvailableMeasurementsInfo();
                if (every != null)
                    foreach (var m in every)
                        all.Add(Channel(m));
                d["measurements"] = all;
            }
            d["dialog_open"] = _events.OpenDialog();
            d["events"] = _events.Recent(Int(a, "events", 20));
            return d;
        }

        delegate object Getter();

        // ---- what changes Bluehill (2026.12.15.2): a sample from a method, a saved sample, parameters, a balance.
        // Each answers what Bluehill says after it (its state, the value read back); a refusal is an ApiError with
        // Bluehill's own code (EnumAPIErrors: SampleNotClosed, ParameterIsReadOnly, FileNotFound...).

        static T Named<T>(string name, string what) where T : struct
        {
            T v;
            if (string.IsNullOrEmpty(name) || !char.IsLetter(name[0]) || !Enum.TryParse<T>(name, false, out v) ||
                !Enum.IsDefined(typeof(T), v))
                throw new ApiError(what == "unit" ? "UnknownUnit" : "ParameterDoesNotExist",
                                   "Bluehill has no " + what + " named " + (name ?? "(none)"));
            return v;
        }

        static void Ok(EnumAPIErrors r, string what)
        {
            if (r != EnumAPIErrors.NoError)
                throw new ApiError(r.ToString(), "Bluehill: " + r + ", " + what);
        }

        static string Text(Dictionary<string, object> a, string key)
        {
            object v;
            return a.TryGetValue(key, out v) && v != null ? Convert.ToString(v, CultureInfo.InvariantCulture) : null;
        }

        Dictionary<string, object> SampleFile(Dictionary<string, object> a, bool fromMethod)
        {
            var api = Api(Int(a, "timeout_s", 12));
            string path = Text(a, "path");
            if (string.IsNullOrEmpty(path) || !File.Exists(path))
                throw new ApiError("FileNotFound", "no file " + (path ?? "(none)") + " at this PC");
            var state = api.GetCurrentState();
            if (SampleOpen(state))
                throw new ApiError("SampleNotClosed", "Bluehill has a sample open (" + state + "): the operator " +
                                   "saves or closes it in Bluehill first");
            var r = (fromMethod ? api.CreateSample(path) : api.ContinueSample(path)).GetAwaiter().GetResult();
            Ok(r, (fromMethod ? "creating a sample from " : "continuing the sample ") + path);
            var w = api.WaitForBluehillState(EnumBluehillState.ReadyToStartTest, Int(a, "wait_s", 20))
                       .GetAwaiter().GetResult();
            var d = new Dictionary<string, object>();
            d["path"] = path;
            d["ready_to_test"] = w == EnumAPIErrors.NoError;
            d["state"] = api.GetCurrentState().ToString();
            d["tested"] = Try(delegate { return (object)api.GetNumberOfTestedSpecimens(); });
            return d;
        }

        Dictionary<string, object> SaveSample(Dictionary<string, object> a)
        {
            var api = Api(Int(a, "timeout_s", 12));
            string path = Text(a, "path");
            if (string.IsNullOrEmpty(path))
                throw new ApiError("FileNotFound", "no path to save to");
            if (File.Exists(path))
                throw new ApiError("FileExists", path + " exists: instront never saves over a file");
            Ok(api.SaveSample(path).GetAwaiter().GetResult(), "saving the sample to " + path);
            var d = new Dictionary<string, object>();
            d["path"] = path;
            d["saved"] = File.Exists(path);
            d["state"] = api.GetCurrentState().ToString();
            return d;
        }

        // One parameter, read (and first set, if `set`): {type: dimension|string|list|bool, id, specimen, unit, value}.
        // specimen 0: the sample's and the default specimen's (Bluehill_API.pdf). A dimension's value is in `unit`.
        object Param(IBluehillAPIService api, Dictionary<string, object> p, bool set)
        {
            string type = Text(p, "type"), id = Text(p, "id");
            int spec = Int(p, "specimen", 0);
            object v;
            p.TryGetValue("value", out v);
            var d = new Dictionary<string, object>();
            d["id"] = id;
            d["specimen"] = spec;
            switch (type)
            {
                case "dimension":
                {
                    var pid = Named<EnumParamsDimension>(id, "dimension parameter");
                    var unit = Named<EnumUnits>(Text(p, "unit"), "unit");
                    if (set)
                        Ok(api.SetParameterDimension(pid, spec, unit, Convert.ToDouble(v, CultureInfo.InvariantCulture))
                              .GetAwaiter().GetResult(), "setting " + id);
                    d["value"] = Num(api.GetParameterDimension(pid, spec, unit));
                    d["unit"] = unit.ToString();
                    break;
                }
                case "string":
                {
                    var pid = Named<EnumParamsString>(id, "text parameter");
                    if (set)
                        Ok(api.SetParameterString(pid, spec, Convert.ToString(v, CultureInfo.InvariantCulture))
                              .GetAwaiter().GetResult(), "setting " + id);
                    d["value"] = api.GetParameterString(pid, spec);
                    break;
                }
                case "list":
                {
                    var pid = Named<EnumParamsList>(id, "choice parameter");
                    if (set)
                        Ok(api.SetParameterListSelectedValue(pid, spec, Convert.ToInt32(v, CultureInfo.InvariantCulture))
                              .GetAwaiter().GetResult(), "setting " + id);
                    var item = api.GetParameterListSelectedItem(pid, spec);
                    d["value"] = item == null ? null : (object)item.Index;
                    d["choice"] = item == null ? null : item.DisplayName;
                    break;
                }
                case "bool":
                {
                    var pid = Named<EnumParamsBool>(id, "yes/no parameter");
                    if (set)
                        Ok(api.SetParameterBool(pid, spec, Convert.ToBoolean(v, CultureInfo.InvariantCulture))
                              .GetAwaiter().GetResult(), "setting " + id);
                    d["value"] = api.GetParameterBool(pid, spec);
                    break;
                }
                default:
                    throw new ApiError("ParameterDoesNotExist", "a parameter's type is dimension, string, list or bool");
            }
            return d;
        }

        // A list of parameters, each read (or set, then read back), in order; the first that fails ends it, and says
        // which (the ones before it are set; the ones after it are not touched).
        Dictionary<string, object> Params(Dictionary<string, object> a, bool set)
        {
            var api = Api(Int(a, "timeout_s", 12));
            var done = new List<object>();
            var d = new Dictionary<string, object>();
            d["params"] = done;
            object ps;
            if (!a.TryGetValue("params", out ps) || !(ps is IEnumerable))
                return d;
            foreach (var x in (IEnumerable)ps)
            {
                var p = x as Dictionary<string, object>;
                if (p == null)
                    continue;
                try { done.Add(Param(api, p, set)); }
                catch (Exception ex)
                {
                    string code;
                    string text = Program.Text(ex, out code);
                    var e = new Dictionary<string, object>();
                    e["id"] = Text(p, "id");
                    e["error"] = text;
                    e["code"] = code ?? (ex is ApiError ? ((ApiError)ex).Code : null);
                    d["failed"] = e;
                    break;
                }
            }
            d["state"] = api.GetCurrentState().ToString();
            return d;
        }

        List<object> ListItems(Dictionary<string, object> a)
        {
            var api = Api(Int(a, "timeout_s", 12));
            var pid = Named<EnumParamsList>(Text(a, "id"), "choice parameter");
            var items = new List<object>();
            var got = api.GetParameterListItems(pid);
            if (got != null)
                foreach (var i in got)
                {
                    var d = new Dictionary<string, object>();
                    d["index"] = i.Index;
                    d["choice"] = i.DisplayName;
                    items.Add(d);
                }
            return items;
        }

        Dictionary<string, object> Balance(Dictionary<string, object> a)
        {
            var api = Api(Int(a, "timeout_s", 12));
            string name = Text(a, "measurement");
            Ok(api.BalanceMeasurement(name).GetAwaiter().GetResult(), "balancing " + name);
            var d = new Dictionary<string, object>();
            d["measurement"] = name;
            d["state"] = api.GetCurrentState().ToString();
            return d;
        }

        static object Try(Getter g)
        {
            try { return g(); }
            catch (Exception ex) { string code; return "unavailable: " + Program.Text(ex, out code); }
        }

        static object Num(double v)
        {
            return double.IsNaN(v) || double.IsInfinity(v) ? null : (object)v;
        }

        // read: {"channels": ["Force", ...]} (empty or absent: every physical channel), each in the unit Bluehill
        // shows it; unknown names are an error that lists the known ones.
        Dictionary<string, object> Read(Dictionary<string, object> a)
        {
            var api = Api(Int(a, "timeout_s", 12));
            var known = new Dictionary<string, MeasurementInfo>(StringComparer.OrdinalIgnoreCase);
            var order = new List<string>();
            var physical = api.GetAvailablePhysicalMeasurementsInfo();
            if (physical != null)
                foreach (var m in physical) { known[m.MeasurementName] = m; order.Add(m.MeasurementName); }
            var wanted = new List<string>();
            object w;
            if (a.TryGetValue("channels", out w) && w is IEnumerable && !(w is string))
                foreach (var x in (IEnumerable)w)
                    wanted.Add(Convert.ToString(x, CultureInfo.InvariantCulture));
            if (wanted.Count == 0)
                wanted = order;
            bool needCalculated = false;
            foreach (var n in wanted)
                if (!known.ContainsKey(n)) { needCalculated = true; break; }
            if (needCalculated)
            {
                var every = api.GetAvailableMeasurementsInfo();
                if (every != null)
                    foreach (var m in every)
                        if (!known.ContainsKey(m.MeasurementName))
                            known[m.MeasurementName] = m;
            }
            var missing = new List<string>();
            foreach (var n in wanted)
                if (!known.ContainsKey(n))
                    missing.Add(n);
            if (missing.Count > 0)
                throw new ApiError("ChannelDoesNotExist", "no channel " + string.Join(", ", missing.ToArray()) +
                                   " in Bluehill now; it has " + string.Join(", ", new List<string>(known.Keys).ToArray()));
            var values = new List<object>();
            foreach (var n in wanted)
            {
                var m = known[n];
                var v = new Dictionary<string, object>();
                v["name"] = m.MeasurementName;
                v["unit"] = m.CurrentUnit.ToString();
                try
                {
                    v["value"] = Num(api.GetMeasurementData(m.MeasurementName, m.CurrentUnit).GetAwaiter().GetResult());
                }
                catch (FaultException ex)
                {
                    // this channel cannot be read now (2026-12-12: the video extensometer's strains, the extensometer
                    // not reachable): the others are still read; a broken connection is not caught here
                    string code;
                    v["value"] = null;
                    v["error"] = Program.Text(ex, out code);
                    if (code != null)
                        v["api_error"] = code;
                }
                v["t"] = DateTime.UtcNow.ToString("o", CultureInfo.InvariantCulture);
                values.Add(v);
            }
            var d = new Dictionary<string, object>();
            d["state"] = api.GetCurrentState().ToString();
            d["values"] = values;
            return d;
        }

        // results: {"table": 1|2, "which": "ResultsOnly"|"StatisticsOnly"|"ResultsAndStatistics"}: the sample open
        // in Bluehill; the table as Bluehill shows it (formatted, its first row the headings) and its values
        // (unformatted), each row kept as Bluehill gives it; per tested specimen its label, end and exclusion.
        Dictionary<string, object> Results(Dictionary<string, object> a)
        {
            var api = Api(Int(a, "timeout_s", 12));
            var state = api.GetCurrentState();
            if (!SampleOpen(state))
                throw new ApiError("SampleNotOpen", "Bluehill shows no sample (" + state +
                                   "): open it in Bluehill (Test > Continue a sample)");
            if (state == EnumBluehillState.Testing || state == EnumBluehillState.CrossheadReturning)
                throw new ApiError("TestIsRunning", "Bluehill is " + state + ": read the results once it ends");
            int table = Int(a, "table", 1);
            object wv;
            string which = a.TryGetValue("which", out wv) && wv != null ? wv.ToString() : "ResultsOnly";
            var kind = (EnumResultsAndStatisticsTable)Enum.Parse(typeof(EnumResultsAndStatisticsTable), which, true);
            var d = new Dictionary<string, object>();
            d["state"] = state.ToString();
            int tested = api.GetNumberOfTestedSpecimens();
            d["tested"] = tested;
            d["table"] = table;
            d["which"] = kind.ToString();
            var specimens = new List<object>();
            for (int i = 1; i <= tested; i++)
            {
                int k = i;
                var s = new Dictionary<string, object>();
                s["index"] = k;
                s["label"] = Try(delegate { return (object)api.GetParameterString(EnumParamsString.SpecimenLabel, k); });
                s["ended_by_end_condition"] = Try(delegate { return (object)api.GetTestEndCondition(k); });
                s["excluded"] = Try(delegate {
                    return (object)api.GetParameterBool(EnumParamsBool.SpecimenExcludedState, k); });
                specimens.Add(s);
            }
            d["specimens"] = specimens;
            if (tested > 0)
            {
                d["formatted"] = Rows(api.GetResultsAndStatisticsTableData(table, kind).GetAwaiter().GetResult());
                d["values"] = Rows(api.GetUnformattedResultsAndStatisticsTableData(table, kind).GetAwaiter().GetResult());
            }
            else
            {
                d["formatted"] = new List<object>();
                d["values"] = new List<object>();
            }
            return d;
        }

        static List<object> Rows(object[][] rows)
        {
            var out_ = new List<object>();
            if (rows == null)
                return out_;
            foreach (var r in rows)
            {
                var row = new List<object>();
                if (r != null)
                    foreach (var c in r)
                        row.Add(Plain(c));
                out_.Add(row);
            }
            return out_;
        }

        // A cell as JSON can carry it: numbers (NaN and infinities as null), text, times in ISO 8601, the rest as text.
        static object Plain(object c)
        {
            if (c == null || c is string || c is bool)
                return c;
            if (c is double)
                return Num((double)c);
            if (c is float)
                return Num((float)c);
            if (c is int || c is long || c is short || c is decimal || c is byte || c is uint || c is ulong)
                return c;
            if (c is DateTime)
                return ((DateTime)c).ToString("o", CultureInfo.InvariantCulture);
            if (c is Enum)
                return c.ToString();
            return Convert.ToString(c, CultureInfo.InvariantCulture);
        }
    }
}
