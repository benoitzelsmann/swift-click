package org.swiftclick.android

import android.app.Application
import org.swiftclick.android.ride.RideSession

class SwiftClickApp : Application() {
    val session: RideSession by lazy { RideSession(this) }
}
