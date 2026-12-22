set(sf18_dir "${SKAKS_ROOT}/sf_nnue/stockfish18")
set(nnue_dir "${SKAKS_ROOT}/sf_nnue" CACHE PATH "Directory containing the Stockfish 18 NNUE files")

function(skaks_nnue_file variable name sha256)
  set(path "${nnue_dir}/${name}")
  if(NOT EXISTS "${path}")
    set(path "${CMAKE_BINARY_DIR}/nnue/${name}")
    if(NOT EXISTS "${path}")
      file(MAKE_DIRECTORY "${CMAKE_BINARY_DIR}/nnue")
      file(DOWNLOAD "https://tests.stockfishchess.org/api/nn/${name}" "${path}.tmp"
           EXPECTED_HASH "SHA256=${sha256}" TLS_VERIFY ON)
      file(RENAME "${path}.tmp" "${path}")
    endif()
  endif()
  file(SHA256 "${path}" actual_hash)
  if(NOT actual_hash STREQUAL sha256)
    message(FATAL_ERROR "Unexpected checksum for ${path}")
  endif()
  set(${variable} "${path}" PARENT_SCOPE)
endfunction()

skaks_nnue_file(nnue_big nn-c288c895ea92.nnue c288c895ea924429ea9092e3f36b2b3c1f00f2a3a4c759ff7e57e79e3b43e4a7)
skaks_nnue_file(nnue_small nn-37f18f62d772.nnue 37f18f62d772f3107e1d6aaca3898c130c3c86f2ab63e6555fbbca20635a899d)

set(sf18_sources
  benchmark.cpp bitboard.cpp evaluate.cpp misc.cpp movegen.cpp movepick.cpp
  position.cpp search.cpp thread.cpp timeman.cpp tt.cpp uci.cpp ucioption.cpp tune.cpp
  syzygy/tbprobe.cpp nnue/nnue_accumulator.cpp nnue/nnue_misc.cpp nnue/network.cpp
  nnue/features/half_ka_v2_hm.cpp nnue/features/full_threats.cpp engine.cpp score.cpp memory.cpp
)
list(TRANSFORM sf18_sources PREPEND "${sf18_dir}/src/")
add_library(sf_nnue_probe STATIC "${sf18_dir}/skaks_adapter.cpp" ${sf18_sources})
set_target_properties(sf_nnue_probe PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_include_directories(sf_nnue_probe PRIVATE "${SKAKS_ROOT}/include")
target_compile_definitions(sf_nnue_probe PRIVATE
  # Skaks can evaluate checked positions in quiescence. Stockfish's assertion
  # there reflects its search contract, while its feature transformer accepts them.
  NDEBUG
  SKAKS_NNUE_BIG_PATH="${nnue_big}"
  SKAKS_NNUE_SMALL_PATH="${nnue_small}"
)
set_source_files_properties("${sf18_dir}/src/nnue/network.cpp" PROPERTIES
  OBJECT_DEPENDS "${nnue_big};${nnue_small}"
)
if(CMAKE_SIZEOF_VOID_P EQUAL 8)
  target_compile_definitions(sf_nnue_probe PRIVATE IS_64BIT)
endif()
find_package(Threads REQUIRED)
target_link_libraries(sf_nnue_probe PUBLIC Threads::Threads)
if(UNIX)
  target_compile_definitions(sf_nnue_probe PRIVATE USE_PTHREADS)
endif()
if(CHESS_ENABLE_NNUE_NEON)
  include(CheckCXXSourceCompiles)
  check_cxx_source_compiles([=[
    #if !defined(__aarch64__) || !defined(__ARM_NEON)
    #error AArch64 NEON unavailable
    #endif
    int main() {}
  ]=] SKAKS_SF18_AARCH64_NEON)
  if(SKAKS_SF18_AARCH64_NEON)
    target_compile_definitions(sf_nnue_probe PRIVATE USE_NEON=8 USE_POPCNT)
    if(APPLE)
      target_compile_options(sf_nnue_probe PRIVATE -march=armv8.2-a+dotprod)
      target_compile_definitions(sf_nnue_probe PRIVATE USE_NEON_DOTPROD)
    endif()
  endif()
endif()
if(MSVC)
  target_compile_definitions(sf_nnue_probe PRIVATE
    DEFAULT_NNUE_DIRECTORY="${nnue_dir}/")
endif()
if(CHESS_ENABLE_IPO)
  include(CheckIPOSupported)
  check_ipo_supported(RESULT sf18_ipo_supported)
  if(sf18_ipo_supported)
    set_property(TARGET sf_nnue_probe PROPERTY INTERPROCEDURAL_OPTIMIZATION TRUE)
  endif()
endif()
