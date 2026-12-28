package frc.lib.slothtune;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import edu.wpi.first.net.WebServer;
import java.io.IOException;
import java.net.ServerSocket;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/**
 * Decision 332: Elastic's File > Download From Robot asks {@code http://robot:5800/?format=json} for
 * the deploy folder's files, lists the {@code .json} ones, then fetches the one picked. Here on a
 * free port, since a laptop's VNC server often holds 5800.
 */
class LayoutServerTest {
  @TempDir Path deploy;

  @Test
  void elasticFindsAndDownloadsTheLayoutAndASecondStartIsSkipped() throws Exception {
    String layout = "{\"version\": 1.0, \"grid_size\": 128, \"tabs\": []}\n";
    Files.writeString(deploy.resolve("drive-team-layout.json"), layout);
    Files.createDirectories(deploy.resolve("swerve"));
    int port;
    try (ServerSocket s = new ServerSocket(0)) {
      port = s.getLocalPort();
    }
    assertTrue(SlothTune.serve(port, deploy.toString()));
    try {
      assertFalse(SlothTune.serve(port, deploy.toString()), "started once per program");
      // HTTP/1.1 as Elastic asks: WPILib 2027's server never answers Java's offer to switch to HTTP/2.
      HttpClient http = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofSeconds(5)).build();
      String list = get(http, port, "/?format=json");
      assertTrue(list.contains("\"files\""), list);
      assertTrue(list.contains("drive-team-layout.json"), list);
      assertEquals(layout, get(http, port, "/drive-team-layout.json"));
    } finally {
      WebServer.stop(port);
    }
  }

  private static String get(HttpClient http, int port, String path) throws IOException, InterruptedException {
    HttpRequest r = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
        .timeout(Duration.ofSeconds(5)).build();
    HttpResponse<String> res = http.send(r, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
    assertEquals(200, res.statusCode(), path);
    return res.body();
  }
}
