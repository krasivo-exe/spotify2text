CXX ?= g++
CXXFLAGS ?= -std=c++20 -O2 -Wall -Wextra -Wpedantic -Iinclude

CORE_SRCS := src/json.cpp src/models.cpp src/parser.cpp src/embed.cpp src/formatters.cpp

.PHONY: test clean

build/s2t_core_tests: $(CORE_SRCS) tests/test_core.cpp
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(CORE_SRCS) tests/test_core.cpp -o $@

test: build/s2t_core_tests
	./build/s2t_core_tests

clean:
	rm -rf build
