package com.mmp.learning.client;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.time.Duration;
import java.util.Map;
import java.util.UUID;

/** Gọi mentoring-service (POST /internal/notifications) để báo like / bình luận blog. Lỗi chỉ ghi log, không chặn thao tác. */
@Component
public class NotificationClient {

    private static final Logger log = LoggerFactory.getLogger(NotificationClient.class);

    private final RestClient restClient;

    public NotificationClient(@Value("${app.mentoring-service.url:http://localhost:8083}") String baseUrl,
                              @Value("${app.security.internal-api-key}") String internalKey) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(Duration.ofSeconds(2));
        factory.setReadTimeout(Duration.ofSeconds(3));
        this.restClient = RestClient.builder()
                .baseUrl(baseUrl)
                .requestFactory(factory)
                .defaultHeader("X-Internal-Token", internalKey)
                .build();
    }

    public void notifyUser(UUID recipientId, String type, String title, String message, String link) {
        try {
            restClient.post().uri("/internal/notifications")
                    .body(Map.of("recipientId", recipientId.toString(), "type", type, "title", title,
                            "message", message, "link", link))
                    .retrieve().toBodilessEntity();
        } catch (Exception e) {
            log.warn("Không gửi được thông báo {} cho {}: {}", type, recipientId, e.getMessage());
        }
    }
}
