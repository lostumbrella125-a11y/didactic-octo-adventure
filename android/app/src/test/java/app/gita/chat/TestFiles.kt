package app.gita.chat

import java.io.File

/** Paths passed in by app/build.gradle.kts (testOptions.unitTests.all). */
object TestFiles {
    private fun dir(prop: String, fallback: String): File {
        val p = System.getProperty(prop)?.takeIf { it.isNotBlank() }
        val f = File(p ?: fallback)
        require(f.isDirectory) { "missing $prop dir: ${f.absolutePath}" }
        return f
    }

    val examples: File get() = dir("contract.examples.dir", "../../docs/schemas/examples")
    val mockServer: File get() = dir("mock.server.dir", "../mock-server")

    fun example(name: String): String = File(examples, name).readText()
}
