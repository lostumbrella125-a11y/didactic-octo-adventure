package app.gita.chat

import android.app.Application

class GitaApp : Application() {
    val container: AppContainer by lazy { AppContainer.create(this) }
}
