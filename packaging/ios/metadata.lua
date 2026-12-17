local metadata =
{
    plugin =
    {
        format = "staticLibrary",
        -- without this the app build never links the library and require( "plugin.s3d" ) fails on the device
        staticLibs = { "plugin_s3d" },
        frameworks = {},
        frameworksOptional = {},
    },
}

return metadata
