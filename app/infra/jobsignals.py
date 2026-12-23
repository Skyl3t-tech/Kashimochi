"""What the job runner (infra/jobs.py) tells the world: the "job" event (throttled), ETAs from the steps' usual
lengths on this device (kept in settings), the phone's memory budget before a heavy step (infra/budget.py), and the
platform's hooks (Android: notification and wake lock; nothing on a computer). Mixed into Jobs.
Written for 2.0 (F09 "rewrite"); no engine code.
"""
import threading
import time

from infra import log


class JobSignals:
    # the "job" event: {id, song, step, state, progress, eta_s, tier, run}. State changes are always sent; progress at
    # most EMIT_EVERY seconds apart per job (4 a second). The 1.10 "song" events are still sent by the steps.
    EMIT_EVERY = 0.25

    def _emit(self, job):
        job.last_emit = time.time()
        if self.events is not None:
            self.events.emit("job", **job.public())

    def _progress(self, job, text):
        now = time.time()
        if job.eta_s is None or job.eta_s < 0:
            job.eta_s = self._eta(job)
        if now - job.last_emit < self.EMIT_EVERY and job.progress < 1.0:
            return
        self._emit(job)
        self._hook("job_progress", self._title(job, text), job.progress, job.eta_s)

    def _eta(self, job):
        """Seconds left from this step's usual length on this device (kept in settings), when the step gives none."""
        rate = self.rates.get(job.step)
        if not rate or job.progress <= 0:
            return -1
        return max(0, round(rate * (1 - job.progress)))

    def _learn_rate(self, job):
        took = time.time() - job.started
        if took <= 0:
            return
        old = self.rates.get(job.step)
        self.rates[job.step] = round(took if not old else 0.7 * old + 0.3 * took, 1)
        try:
            self.settings.update({"job_rates": dict(self.rates)})
        except Exception:
            log.error("jobs", "couldn't keep the step's usual length")

    def _admit(self, job):
        """On a phone: the device's tier, and whether there's memory for this heavy step now (None = yes)."""
        if not self.budget:
            return None
        from infra import budget
        facts = self.P.facts
        t = budget.tier(facts.device().ram_total)
        job.tier = t["name"]
        what = self.memory.get(job.step)
        if not what:
            return None
        model = job.args.get("model") or (self.settings or {}).get("model") or t["whisper"]
        refused = budget.admit(facts, what, model=model)
        free = facts.ram_available()
        if refused and what == "whisper":  # short of memory just now: a lighter speech model rather than no lyrics
            for m in budget.smaller(model):
                if free >= budget.needed(facts, what, m):
                    log.say("jobs", f"{job.step} for {job.song}: not enough memory for {model}, done with {m}")
                    job.args = {**job.args, "model": m, "smaller": True}
                    model, refused = m, None
                    break
        self._memory_log(job, what, model, free, budget.needed(facts, what, model), refused)
        return refused

    def _memory_log(self, job, what, model, free, need, refused):
        """The memory before a heavy step on a phone, and once it ends the least that was free and the most the app
        held, looked at every second (budget.py's figures are checked against these lines in a problem report)."""
        facts, name = self.P.facts, f"{job.step} for {job.song}" + (f" with {model}" if what == "whisper" else "")
        own = getattr(facts, "ram_own", lambda: 0)

        def mb(n):
            return f"{n / (1 << 20):.0f} MB"
        log.say("memory", f"{name}: {mb(free)} free, {mb(need)} needed, the app holds {mb(own())}" +
                (": refused" if refused else ""))
        if refused:
            return

        def watch():
            least, most = free, own()
            while job.id in self.running:
                least, most = min(least, facts.ram_available()), max(most, own())
                time.sleep(1.0)
            log.say("memory", f"{name}, ended: at least {mb(least)} stayed free, the app held up to {mb(most)}, "
                    f"now {mb(own())}")
        threading.Thread(target=watch, name="memory-log", daemon=True).start()

    @staticmethod
    def _title(job, text=""):
        return text or f"{job.step}: {job.song}"

    def _hook(self, name, *args):
        hooks = getattr(self.P, "hooks", None) if self.P else None
        if hooks is not None:
            try:
                getattr(hooks, name)(*args)
            except Exception:
                log.error("jobs", f"hook {name}")
