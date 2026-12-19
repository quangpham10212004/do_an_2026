package com.mmp.payment.gateway;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.mmp.payment.entity.Transaction;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.math.BigDecimal;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.TreeMap;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicReference;

import static org.assertj.core.api.Assertions.assertThat;

/** US-56 — URL thanh toán VNPay + kiểm chữ ký IPN/return (PRD-PAY-10, 11). */
class VnpayClientTest {

    private static final String TEST_SECRET = "SECRETSECRETSECRETSECRETSECRET12";
    private static final String PAY_URL = "https://sandbox.vnpaytest.vn/paymentv2/vpcpay.html";
    private static final String API_URL = "https://sandbox.vnpayment.vn/merchant_webapi/api/transaction";
    private final VnpayClient client = new VnpayClient("TESTCODE", TEST_SECRET, PAY_URL, API_URL,
            "http://localhost:3000/", Duration.ofMinutes(15), false);

    @Test
    void configuredOnlyWithKeys() {
        assertThat(client.configured()).isTrue();
        assertThat(new VnpayClient("", "", "u", "u", "f", Duration.ofMinutes(15), false).configured()).isFalse();
    }

    @Test
    void sandboxReturnSettlementRequiresOptInLoopbackAndSandboxUrls() {
        assertThat(client.settlesSandboxReturn()).isFalse();
        assertThat(new VnpayClient("TESTCODE", TEST_SECRET, PAY_URL, API_URL,
                "http://localhost:3000", Duration.ofMinutes(15), true).settlesSandboxReturn()).isTrue();
        assertThat(new VnpayClient("TESTCODE", TEST_SECRET, PAY_URL, API_URL,
                "https://app.example.com", Duration.ofMinutes(15), true).settlesSandboxReturn()).isFalse();
        assertThat(new VnpayClient("TESTCODE", TEST_SECRET, "https://pay.vnpay.vn/vpcpay.html", API_URL,
                "http://localhost:3000", Duration.ofMinutes(15), true).settlesSandboxReturn()).isFalse();
        assertThat(new VnpayClient("TESTCODE", TEST_SECRET, PAY_URL, "https://pay.vnpay.vn/transaction",
                "http://localhost:3000", Duration.ofMinutes(15), true).settlesSandboxReturn()).isFalse();
    }

    @Test
    void txnRefAndAmountFollowVnpayFormats() {
        UUID id = UUID.fromString("123e4567-e89b-12d3-a456-426614174000");
        assertThat(client.txnRef(id)).isEqualTo("123e4567e89b12d3a456426614174000").matches("[0-9a-f]{32}");
        assertThat(VnpayClient.amount(new BigDecimal("200000.00"))).isEqualTo("20000000");
        assertThat(VnpayClient.amount(new BigDecimal("150000"))).isEqualTo("15000000");
    }

    @Test
    void paymentUrlIsSignedSortedAndExpiresAfter15Minutes() {
        Map<String, String> p = query(client.createPaymentUrl(tx("20261015101500"), "1.2.3.4"));
        assertThat(p).containsEntry("vnp_Amount", "20000000")
                .containsEntry("vnp_TmnCode", "TESTCODE")
                .containsEntry("vnp_CreateDate", "20261015101500")
                .containsEntry("vnp_ExpireDate", "20261015103000")
                .containsEntry("vnp_ReturnUrl", "http://localhost:3000/payment/return/vnpay")
                .containsEntry("vnp_IpAddr", "1.2.3.4")
                .containsEntry("vnp_Version", "2.1.0");
        assertThat(p.get("vnp_OrderInfo")).matches("[A-Za-z0-9 ]+"); // ASCII, không dấu, không ký tự đặc biệt
        // Chữ ký của chính URL này phải kiểm lại được (cùng thuật toán với IPN)
        assertThat(client.verify(p)).isTrue();
    }

    @Test
    void callbackMapsAmountAndResult() {
        Map<String, String> result = new TreeMap<>(Map.of(
                "vnp_TmnCode", "TESTCODE", "vnp_TxnRef", "order123", "vnp_Amount", "20000000",
                "vnp_ResponseCode", "00", "vnp_TransactionStatus", "00", "vnp_TransactionNo", "14226112"));
        result.put("vnp_SecureHash", client.hmac(VnpayClient.encode(result)));
        var cb = client.verifyCallback(result).orElseThrow();
        assertThat(cb.amount()).isEqualByComparingTo("200000");
        assertThat(cb.paid()).isTrue();
        assertThat(cb.providerReference()).isEqualTo("14226112");
        assertThat(VnpayClient.failureReason("24")).isEqualTo("PAYMENT_CANCELLED");
    }

    @Test
    void signedCheckoutUrlIsNotAPaymentResult() {
        Map<String, String> params = query(client.createPaymentUrl(tx("20261015101500"), null));
        assertThat(client.verifyCallback(params)).isEmpty();
    }

    @Test
    void queryRequiresAnAuthenticatedResponseForTheSameOrderAndAmount() throws IOException {
        AtomicReference<Map<String, Object>> response = new AtomicReference<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/transaction", exchange -> {
            byte[] json = new ObjectMapper().writeValueAsBytes(response.get());
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, json.length);
            try (var body = exchange.getResponseBody()) {
                body.write(json);
            }
        });
        server.start();
        try {
            VnpayClient querying = new VnpayClient("TESTCODE", TEST_SECRET, "http://localhost",
                    "http://127.0.0.1:" + server.getAddress().getPort() + "/transaction",
                    "http://localhost:3000", Duration.ofMinutes(15), false);
            Transaction transaction = tx("20261015101500");
            Map<String, Object> values = new LinkedHashMap<>();
            values.put("vnp_ResponseId", "response123");
            values.put("vnp_Command", "querydr");
            values.put("vnp_ResponseCode", "00");
            values.put("vnp_Message", "Success");
            values.put("vnp_TmnCode", "TESTCODE");
            values.put("vnp_TxnRef", transaction.getProviderTxnRef());
            values.put("vnp_Amount", 20000000);
            values.put("vnp_TransactionNo", "14226112");
            values.put("vnp_TransactionType", "01");
            values.put("vnp_TransactionStatus", "00");
            String prefix = "response123|querydr|00|Success|TESTCODE|" + transaction.getProviderTxnRef();
            values.put("vnp_SecureHash", client.hmac(prefix + "|20000000|||14226112|01|00|||"));
            response.set(values);
            assertThat(querying.query(transaction).outcome()).isEqualTo(RedirectGateway.QueryOutcome.SUCCESS);

            values.remove("vnp_SecureHash");
            assertThat(querying.query(transaction).outcome()).isEqualTo(RedirectGateway.QueryOutcome.PENDING);

            values.put("vnp_Amount", 10000000);
            values.put("vnp_SecureHash", client.hmac(prefix + "|10000000|||14226112|01|00|||"));
            assertThat(querying.query(transaction).outcome()).isEqualTo(RedirectGateway.QueryOutcome.PENDING);
        } finally {
            server.stop(0);
        }
    }

    @Test
    void verifyRejectsTamperedOrMissingSignature() {
        Map<String, String> p = query(client.createPaymentUrl(tx("20261015101500"), null));
        Map<String, String> tampered = new LinkedHashMap<>(p);
        tampered.put("vnp_Amount", "100");
        assertThat(client.verify(tampered)).isFalse();
        Map<String, String> unsigned = new LinkedHashMap<>(p);
        unsigned.remove("vnp_SecureHash");
        assertThat(client.verify(unsigned)).isFalse();
    }

    @Test
    void verifyIgnoresHashTypeAndNonVnpParamsAndAcceptsUppercaseHash() {
        Map<String, String> p = new TreeMap<>(query(client.createPaymentUrl(tx("20261015101500"), null)));
        p.put("vnp_SecureHashType", "HmacSHA512");
        p.put("utm_source", "x");
        p.put("vnp_SecureHash", p.get("vnp_SecureHash").toUpperCase());
        assertThat(client.verify(p)).isTrue();
    }

    @Test
    void encodeMatchesVnpayDemoEncoding() {
        Map<String, String> m = new TreeMap<>(Map.of("vnp_OrderInfo", "Thanh toan don", "vnp_ReturnUrl", "http://a/b?c=1"));
        assertThat(VnpayClient.encode(m)).isEqualTo("vnp_OrderInfo=Thanh+toan+don&vnp_ReturnUrl=http%3A%2F%2Fa%2Fb%3Fc%3D1");
    }

    static Transaction tx(String createdAt) {
        Transaction t = new Transaction();
        t.setAmount(new BigDecimal("200000.00"));
        t.setProviderTxnRef("123e4567e89b12d3a456426614174000");
        t.setProviderCreatedAt(createdAt);
        return t;
    }

    static Map<String, String> query(String url) {
        Map<String, String> m = new LinkedHashMap<>();
        for (String kv : URI.create(url).getRawQuery().split("&")) {
            String[] parts = kv.split("=", 2);
            m.put(URLDecoder.decode(parts[0], StandardCharsets.US_ASCII), URLDecoder.decode(parts[1], StandardCharsets.US_ASCII));
        }
        return m;
    }
}
