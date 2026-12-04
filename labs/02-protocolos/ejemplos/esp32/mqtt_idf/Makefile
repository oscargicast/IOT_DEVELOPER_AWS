# Build and flash the ESP-IDF version of the MQTT example. Type "make" for the list.
#
#   make menuconfig   set Wi-Fi, broker IP and device id (once)
#   make run          build, flash and open the serial monitor
#
# Every command loads ESP-IDF from $(IDF_DIR), like idfenv, so you do not need
# to run idfenv first. IDF_PYTHON_ENV_PATH is unset because an idfenv loaded
# before updating ESP-IDF leaves a Python without the current version's modules.
#
# The serial port is detected automatically. If it picks the wrong one:
#   make run PORT=/dev/cu.usbserial-0001
#
# The default chip is the classic ESP32 ("ESP32 Dev Module"). Another board:
#   make set-target TARGET=esp32s3

SHELL := /bin/bash
IDF_DIR ?= $(HOME)/esp-idf
PORT ?=
TARGET ?= esp32

IDF_ENV = unset IDF_PYTHON_ENV_PATH; . "$(IDF_DIR)/export.sh" >/dev/null || exit 1
IDF = $(IDF_ENV); idf.py $(if $(PORT),-p $(PORT))

.DEFAULT_GOAL := help
.PHONY: help menuconfig build flash monitor run set-target clean

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  make %-11s %s\n", $$1, $$2}'

menuconfig: ## Set Wi-Fi, broker IP and device id ("Laboratorio MQTT" menu)
	@$(IDF) menuconfig

build: ## Compile the firmware
	@$(IDF) build

flash: ## Compile if needed and write it to the board
	@$(IDF) flash

monitor: ## Open the serial monitor (Ctrl+] to exit)
	@$(IDF) monitor

run: ## Flash and open the monitor in one step
	@$(IDF) flash monitor

set-target: ## Change the chip, e.g. TARGET=esp32s3 (resets sdkconfig)
	@$(IDF) set-target $(TARGET)

clean: ## Delete everything the build generated
	@$(IDF) fullclean
