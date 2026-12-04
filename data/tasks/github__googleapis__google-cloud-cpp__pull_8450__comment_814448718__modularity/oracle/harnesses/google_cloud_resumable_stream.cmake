function(add_google_cloud_resumable_stream_oracle)
  add_executable(google_cloud_resumable_stream_oracle
                 "${GOOGLE_CLOUD_ORACLE_HARNESS}")
  target_link_libraries(
    google_cloud_resumable_stream_oracle
    PRIVATE google-cloud-cpp::common)
  target_compile_options(google_cloud_resumable_stream_oracle
                         PRIVATE -O0 -g --coverage)
  target_link_options(google_cloud_resumable_stream_oracle PRIVATE --coverage)
  if (GOOGLE_CLOUD_ORACLE_DEFINITION)
    target_compile_definitions(
      google_cloud_resumable_stream_oracle
      PRIVATE "${GOOGLE_CLOUD_ORACLE_DEFINITION}")
  endif ()
endfunction()

cmake_language(DEFER CALL add_google_cloud_resumable_stream_oracle)
