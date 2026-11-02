# kotlinx.serialization and OkHttp ship their own consumer rules.
# Keep the @Serializable models' generated serializers (belt and braces for R8 full mode).
-keepattributes *Annotation*, InnerClasses
-keep,includedescriptorclasses class app.gita.chat.data.**$$serializer { *; }
-keepclassmembers class app.gita.chat.data.** {
    *** Companion;
}
-keepclasseswithmembers class app.gita.chat.data.** {
    kotlinx.serialization.KSerializer serializer(...);
}
