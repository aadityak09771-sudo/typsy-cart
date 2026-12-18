const { withProjectBuildGradle } = require('expo/config-plugins');

const MARKER = '// @tipsycart-windows-cmake-path-fix';

const GRADLE_SNIPPET = `${MARKER}
import org.apache.tools.ant.taskdefs.condition.Os

subprojects { subproject ->
  if (Os.isFamily(Os.FAMILY_WINDOWS)) {
    ["com.android.library", "com.android.application"].each { pluginId ->
      subproject.plugins.withId(pluginId) {
        def androidExt = subproject.extensions.findByName("android")
        if (androidExt != null) {
          androidExt.defaultConfig {
            externalNativeBuild {
              cmake {
                arguments "-DCMAKE_OBJECT_PATH_MAX=258"
              }
            }
          }
          androidExt.externalNativeBuild {
            cmake {
              def shortId = Integer.toHexString(subproject.name.hashCode())
              buildStagingDirectory = new File(System.getProperty("java.io.tmpdir"), "x/\${shortId}")
            }
          }
        }
      }
    }
  }
}
`;

module.exports = function withWindowsCmakePathFix(config) {
  return withProjectBuildGradle(config, (config) => {
    if (config.modResults.language === 'groovy' && !config.modResults.contents.includes(MARKER)) {
      const target = 'apply plugin: "expo-root-project"';
      if (config.modResults.contents.includes(target)) {
        config.modResults.contents = config.modResults.contents.replace(
          target,
          `${GRADLE_SNIPPET}\n${target}`
        );
      } else {
        config.modResults.contents = `${config.modResults.contents.trimEnd()}\n${GRADLE_SNIPPET}`;
      }
    }
    return config;
  });
};
