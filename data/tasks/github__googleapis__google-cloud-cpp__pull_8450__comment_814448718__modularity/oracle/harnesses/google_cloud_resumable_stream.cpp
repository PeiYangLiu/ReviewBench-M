#include "google/cloud/pubsublite/internal/resumable_async_streaming_read_write_rpc.h"

#include <chrono>
#include <iostream>
#include <memory>

namespace gc = ::google::cloud;
namespace psi = ::google::cloud::pubsublite_internal;

struct Request {};
struct Response {};

struct State {
  int attempts = 0;
  int initialized = 0;
  int finishes = 0;
};

class OneRetryPolicy : public gc::internal::RetryPolicy {
 public:
  bool OnFailure(gc::Status const&) override {
    ++failures_;
    return failures_ == 1;
  }

  bool IsExhausted() const override { return failures_ > 1; }

  bool IsPermanentFailure(gc::Status const&) const override { return false; }

 private:
  int failures_ = 0;
};

class ZeroBackoffPolicy : public gc::internal::BackoffPolicy {
 public:
  std::unique_ptr<gc::internal::BackoffPolicy> clone() const override {
    return std::unique_ptr<gc::internal::BackoffPolicy>(
        new ZeroBackoffPolicy);
  }

  std::chrono::milliseconds OnCompletion() override {
    return std::chrono::milliseconds(0);
  }
};

class FakeStream : public gc::AsyncStreamingReadWriteRpc<Request, Response> {
 public:
  FakeStream(std::shared_ptr<State> state, int attempt)
      : state_(std::move(state)), attempt_(attempt) {}

  void Cancel() override {}

  gc::future<bool> Start() override {
    return gc::make_ready_future(attempt_ > 1);
  }

  gc::future<absl::optional<Response>> Read() override {
    return gc::make_ready_future(absl::optional<Response>(Response{}));
  }

  gc::future<bool> Write(Request const&, grpc::WriteOptions) override {
    return gc::make_ready_future(true);
  }

  gc::future<bool> WritesDone() override {
    return gc::make_ready_future(true);
  }

  gc::future<gc::Status> Finish() override {
    ++state_->finishes;
    if (attempt_ == 1) {
      return gc::make_ready_future(
          gc::Status(gc::StatusCode::kUnavailable, "retry"));
    }
    return gc::make_ready_future(gc::Status());
  }

 private:
  std::shared_ptr<State> state_;
  int attempt_;
};

int main() {
  auto state = std::make_shared<State>();

  psi::RetryPolicyFactory retry_factory = [] {
    return std::unique_ptr<gc::internal::RetryPolicy>(new OneRetryPolicy);
  };
  auto backoff = std::make_shared<ZeroBackoffPolicy>();

#if defined(GOOGLE_CLOUD_ORACLE_TASK65_EXACT)
  psi::AsyncSleeper sleeper = [](std::chrono::duration<double>) {
    return gc::make_ready_future();
  };
#else
  psi::AsyncSleeper sleeper = [](std::chrono::milliseconds) {
    return gc::make_ready_future();
  };
#endif

  psi::AsyncStreamFactory<Request, Response> stream_factory = [state] {
    int const attempt = ++state->attempts;
    return std::unique_ptr<
        gc::AsyncStreamingReadWriteRpc<Request, Response>>(
        new FakeStream(state, attempt));
  };

#if defined(GOOGLE_CLOUD_ORACLE_TASK67_EXACT)
  psi::StreamInitializer<Request, Response> initializer =
      [state](std::shared_ptr<std::unique_ptr<
                  gc::AsyncStreamingReadWriteRpc<Request, Response>>> stream) {
        ++state->initialized;
        return gc::make_ready_future(
            gc::StatusOr<std::shared_ptr<std::unique_ptr<
                gc::AsyncStreamingReadWriteRpc<Request, Response>>>>(
                std::move(stream)));
      };
#else
  psi::StreamInitializer<Request, Response> initializer =
      [state](std::unique_ptr<
                  gc::AsyncStreamingReadWriteRpc<Request, Response>> stream) {
        ++state->initialized;
        return gc::make_ready_future(
            gc::StatusOr<std::unique_ptr<
                gc::AsyncStreamingReadWriteRpc<Request, Response>>>(
                std::move(stream)));
      };
#endif

  auto stream = psi::MakeResumableAsyncStreamingReadWriteRpcImpl<
      Request, Response>(std::move(retry_factory), std::move(backoff),
                         std::move(sleeper), std::move(stream_factory),
                         std::move(initializer));
  auto status = stream->Start();
  bool const pending = !status.is_ready();

#if defined(GOOGLE_CLOUD_ORACLE_TASK65_EXACT)
  stream->Finish().get();
#else
  stream->Shutdown().get();
#endif

  bool const ok = status.get().ok();
  std::cout << "attempts=" << state->attempts
            << " initialized=" << state->initialized
            << " finishes=" << state->finishes << " pending=" << pending
            << " status=" << ok << "\n";
  return state->attempts == 2 && state->initialized == 1 &&
                 state->finishes == 2 && pending && ok
             ? 0
             : 1;
}
