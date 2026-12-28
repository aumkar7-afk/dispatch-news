package app.dispatch.news;

import android.app.job.JobParameters;
import android.app.job.JobService;

/** Runs every few hours while the phone is idle: installs a newer build of Gist if there is one. */
public class UpdateJob extends JobService {
    @Override
    public boolean onStartJob(final JobParameters params) {
        new Thread(() -> {
            UpdateManager.run(getApplicationContext());
            jobFinished(params, false);
        }, "gist-update-job").start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return false;
    }
}
