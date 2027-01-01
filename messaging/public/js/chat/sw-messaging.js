// Copyright (c) 2025, Avunu LLC
// License: MIT. See license.txt

/**
 * The desk's push worker as it was before /messaging/sw.js, for the browsers that still have it:
 * it runs the new one's code. The next time the chat opens there, the new one takes its place
 * (retireOldWorker in pushNotifications.ts).
 */

/* eslint-env serviceworker */
importScripts("/messaging/sw.js");
