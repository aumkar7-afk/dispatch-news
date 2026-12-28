package app.dispatch.news;

import android.app.job.JobParameters;
import android.app.job.JobService;

/** The safety net behind the alarm: every hour, and as soon as there is a connection again after a failed look. */
public class AlertJob extends JobService {
    @Override
    public boolean onStartJob(JobParameters p) {
        Alerts.look(this, p.getJobId() == Alerts.JOB_RETRY ? "retry" : "hourly", () -> jobFinished(p, false));
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters p) {
        return false;
    }
}
