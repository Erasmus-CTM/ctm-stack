// SPDX-License-Identifier: AGPL-3.0-or-later
// The shared Maxima session of the measurement driver, with a deadline for each question.
//
// A question that runs past the driver's deadline leaves its calculation in the shared session: the session
// then refuses the next question ("Concurrent trusted Maxima calls are not supported") until the periodic
// restart. After a deadline the session is stopped, the question's own work is cut off from it for good (a
// late call of that work finds a session that refuses to start, so it cannot start a worker of its own),
// and the next question gets a new session.
export class DeadlineError extends Error {
  constructor(ms) { super('driver deadline ' + ms + ' ms'); this.name = 'DeadlineError'; }
}

export class DeadlineSessions {
  // make() gives a new session: an object with stop(reason) and start().
  constructor(make) { this.make = make; this.session = make(); this.restarts = 0; this.abandoned = 0; }

  // work(session) runs one question on the current session. A deadline gives DeadlineError after the session is replaced.
  async run(work, ms) {
    const session = this.session;
    let timer;
    const deadline = new Promise((_, reject) => { timer = setTimeout(() => reject(new DeadlineError(ms)), ms); });
    try {
      return await Promise.race([work(session), deadline]);
    } catch (error) {
      if (error instanceof DeadlineError) await this.replace(session, 'driver deadline');
      throw error;
    } finally { clearTimeout(timer); }
  }

  // Stop the session of the driver (also for the periodic restart); the next question starts a new one.
  async replace(session = this.session, reason = 'periodic restart') {
    if (session === this.session) { this.session = this.make(); this.restarts++; }
    // The abandoned work may still call this session: it must not start a worker again.
    session.start = async () => { throw new Error('Maxima session abandoned: ' + reason); };
    this.abandoned++;
    await session.stop(reason);
  }
}
