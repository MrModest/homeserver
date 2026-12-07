FROM golang:1.26-alpine3.24@sha256:ecb67f987aa1a57794c91d19ade7ae0209f2f0f5496aaef9e6ae85ddf92d02ab AS builder
RUN apk add --no-cache git patch
WORKDIR /app
# Keep the SMTP parser, attachment forwarding and delivery error handling upstream.
RUN git init && git remote add origin https://github.com/KostyaEsmukov/smtp_to_telegram.git \
    && git fetch --depth 1 origin 94c1c3831ac26485966a97a9f370ba85aaa9e5a5 \
    && git checkout --detach FETCH_HEAD
COPY formatting.patch telegram_html.go telegram_html_test.go ./
RUN patch -p1 < formatting.patch \
    && go test ./... \
    && CGO_ENABLED=0 go build -tags urfave_cli_no_docs \
       -ldflags '-s -w -X main.Version=94c1c38-telegram-html' -o /smtp_to_telegram

FROM alpine:3.24@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf
RUN apk add --no-cache ca-certificates mailcap
COPY --from=builder /smtp_to_telegram /smtp_to_telegram
USER daemon
ENV ST_SMTP_LISTEN=0.0.0.0:2525
EXPOSE 2525
ENTRYPOINT ["/smtp_to_telegram"]
