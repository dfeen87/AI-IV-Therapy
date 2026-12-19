// Copyright (c) Don Michael Feeney Jr.
// Licensed under the MIT License.

/*
 * REST API Server Implementation
 */

#include "rest_api_server.hpp"
#include <chrono>
#include <iomanip>
#include <sstream>
#include <algorithm>
#include <iostream>
#include <sys/time.h>

namespace ivsys {

namespace {
std::string qualified_number(double value, bool qualified, int precision) {
    if (!qualified || !std::isfinite(value)) return "null";
    std::ostringstream out;
    out << std::fixed << std::setprecision(precision) << value;
    return out.str();
}
}

RestApiServer::RestApiServer(int port, const std::string& bind_address)
    : port_(port), bind_address_(bind_address), server_socket_(-1), running_(false) {
    
    // Initialize with default values
    current_telemetry_ = {0, 0, 0, 0, 0, 0, ""};
    current_state_ = {0, 0, 0, 0, 0};
    current_control_ = {0, "", ""};
}

RestApiServer::~RestApiServer() {
    stop();
}

bool RestApiServer::start() {
    if (running_.load()) {
        return false;  // Already running
    }
    
    // Create socket
    server_socket_ = socket(AF_INET, SOCK_STREAM, 0);
    if (server_socket_ < 0) {
        std::cerr << "Failed to create server socket" << std::endl;
        return false;
    }
    
    // Set socket options to allow reuse
    int opt = 1;
    if (setsockopt(server_socket_, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt)) < 0) {
        std::cerr << "Failed to set socket options" << std::endl;
        close(server_socket_);
        return false;
    }
    
    // Bind to address
    struct sockaddr_in address;
    address.sin_family = AF_INET;
    address.sin_port = htons(port_);
    
    if (bind_address_ == "0.0.0.0") {
        address.sin_addr.s_addr = INADDR_ANY;
    } else {
        if (inet_pton(AF_INET, bind_address_.c_str(), &address.sin_addr) <= 0) {
            std::cerr << "Invalid bind address" << std::endl;
            close(server_socket_);
            return false;
        }
    }
    
    if (bind(server_socket_, (struct sockaddr*)&address, sizeof(address)) < 0) {
        std::cerr << "Failed to bind to port " << port_ << std::endl;
        close(server_socket_);
        return false;
    }
    
    // Start listening
    if (listen(server_socket_, 10) < 0) {
        std::cerr << "Failed to listen on socket" << std::endl;
        close(server_socket_);
        return false;
    }
    
    // Start server thread
    running_.store(true);
    server_thread_ = std::thread(&RestApiServer::server_loop, this);
    
    std::cout << "REST API Server started on " << bind_address_ << ":" << port_ << std::endl;
    return true;
}

void RestApiServer::stop() {
    if (running_.load()) {
        running_.store(false);
        
        // Close server socket to unblock accept()
        if (server_socket_ >= 0) {
            close(server_socket_);
            server_socket_ = -1;
        }
        
        // Wait for thread to finish
        if (server_thread_.joinable()) {
            server_thread_.join();
        }
        
        std::cout << "REST API Server stopped" << std::endl;
    }
}

void RestApiServer::server_loop() {
    while (running_.load()) {
        struct sockaddr_in client_addr;
        socklen_t client_len = sizeof(client_addr);
        
        int client_socket = accept(server_socket_, (struct sockaddr*)&client_addr, &client_len);
        
        if (client_socket < 0) {
            if (running_.load()) {
                std::cerr << "Accept failed" << std::endl;
            }
            break;
        }
        
        // Handle client in same thread (simple implementation)
        // Could be improved with thread pool for production
        handle_client(client_socket);
        close(client_socket);
    }
}

void RestApiServer::handle_client(int client_socket) {
    // Set a 5-second receive timeout to prevent slow-loris denial-of-service
    struct timeval tv;
    tv.tv_sec = 5;
    tv.tv_usec = 0;
    if (setsockopt(client_socket, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv)) < 0) {
        std::cerr << "Warning: failed to set SO_RCVTIMEO on client socket" << std::endl;
    }

    char buffer[MAX_REQUEST_SIZE];
    ssize_t bytes_read = recv(client_socket, buffer, sizeof(buffer) - 1, 0);
    
    if (bytes_read <= 0 || static_cast<size_t>(bytes_read) >= MAX_REQUEST_SIZE) {
        if (static_cast<size_t>(bytes_read) >= MAX_REQUEST_SIZE) {
            std::string response = build_http_response(400, build_json_error("Request too large"));
            send(client_socket, response.c_str(), response.length(), 0);
        }
        return;
    }
    
    buffer[bytes_read] = '\0';
    std::string request(buffer);
    
    // Parse HTTP method and path
    std::istringstream request_stream(request);
    std::string method, path, version;
    request_stream >> method >> path >> version;

    // Validate path: reject traversal patterns
    if (path.find("..") != std::string::npos ||
        path.find('\\') != std::string::npos) {
        std::string response = build_http_response(400, build_json_error("Bad request"));
        send(client_socket, response.c_str(), response.length(), 0);
        return;
    }
    
    // Route request
    std::string response = route_request(method, path);
    
    // Send response
    send(client_socket, response.c_str(), response.length(), 0);
}

std::string RestApiServer::route_request(const std::string& method, const std::string& path) {
    // Only support GET for safety (read-only API)
    if (method != "GET") {
        return build_http_response(405, build_json_error("Method not allowed"));
    }
    
    // Route to appropriate handler
    if (path == "/api/status" || path == "/api/status/") {
        return build_http_response(200, handle_status());
    } else if (path == "/api/telemetry" || path == "/api/telemetry/") {
        return build_http_response(200, handle_telemetry());
    } else if (path == "/api/telemetry/history" || path == "/api/telemetry/history/") {
        return build_http_response(200, handle_telemetry_history());
    } else if (path == "/api/control" || path == "/api/control/") {
        return build_http_response(200, handle_control());
    } else if (path == "/api/state" || path == "/api/state/") {
        return build_http_response(200, handle_state());
    } else if (path == "/api/alerts" || path == "/api/alerts/") {
        return build_http_response(200, handle_alerts());
    } else if (path == "/api/config" || path == "/api/config/") {
        return build_http_response(200, handle_config());
    } else if (path == "/" || path == "/api" || path == "/api/") {
        // Root endpoint - list available endpoints
        std::ostringstream json;
        json << "{"
             << "\"service\":\"AI-IV Therapy REST API\","
             << "\"version\":\"5.1.0\","
             << "\"endpoints\":["
             << "\"/api/status\","
             << "\"/api/telemetry\","
             << "\"/api/telemetry/history\","
             << "\"/api/control\","
             << "\"/api/state\","
             << "\"/api/alerts\","
             << "\"/api/config\""
             << "]"
             << "}";
        return build_http_response(200, json.str());
    } else {
        return build_http_response(404, build_json_error("Endpoint not found"));
    }
}

std::string RestApiServer::handle_status() {
    std::lock_guard<std::mutex> lock(data_mutex_);
    
    std::ostringstream json;
    json << "{"
         << "\"status\":\"running\","
         << "\"timestamp\":\"" << get_current_timestamp() << "\","
         << "\"api_version\":\"5.1.0\","
         << "\"system\":\"AI-IV Therapy Control System\""
         << "}";
    
    return json.str();
}

std::string RestApiServer::handle_telemetry() {
    std::lock_guard<std::mutex> lock(data_mutex_);
    
    std::ostringstream json;
    json << std::fixed << std::setprecision(2);
    json << "{"
         << "\"timestamp\":\"" << current_telemetry_.timestamp << "\","
         << "\"input_valid\":" << (current_telemetry_.input_valid ? "true" : "false") << ","
         << "\"hydration_pct\":" << qualified_number(current_telemetry_.hydration_pct, current_telemetry_.input_valid, 2) << ","
         << "\"heart_rate_bpm\":" << qualified_number(current_telemetry_.heart_rate_bpm, current_telemetry_.input_valid, 2) << ","
         << "\"temp_celsius\":" << qualified_number(current_telemetry_.temp_celsius, current_telemetry_.input_valid, 2) << ","
         << "\"spo2_pct\":" << qualified_number(current_telemetry_.spo2_pct, current_telemetry_.input_valid, 2) << ","
         << "\"lactate_mmol\":" << qualified_number(current_telemetry_.lactate_mmol, current_telemetry_.input_valid, 2) << ","
         << "\"cardiac_output_L_min\":" << qualified_number(current_telemetry_.cardiac_output_L_min, current_telemetry_.input_valid, 2)
         << "}";
    
    return json.str();
}

std::string RestApiServer::handle_telemetry_history() {
    std::lock_guard<std::mutex> lock(data_mutex_);
    
    std::ostringstream json;
    json << std::fixed << std::setprecision(2);
    json << "{\"history\":[";
    
    for (size_t i = 0; i < telemetry_history_.size(); ++i) {
        if (i > 0) json << ",";
        const auto& t = telemetry_history_[i];
        json << "{"
             << "\"timestamp\":\"" << t.timestamp << "\","
             << "\"input_valid\":" << (t.input_valid ? "true" : "false") << ","
             << "\"hydration_pct\":" << qualified_number(t.hydration_pct, t.input_valid, 2) << ","
             << "\"heart_rate_bpm\":" << qualified_number(t.heart_rate_bpm, t.input_valid, 2) << ","
             << "\"temp_celsius\":" << qualified_number(t.temp_celsius, t.input_valid, 2) << ","
             << "\"spo2_pct\":" << qualified_number(t.spo2_pct, t.input_valid, 2) << ","
             << "\"lactate_mmol\":" << qualified_number(t.lactate_mmol, t.input_valid, 2) << ","
             << "\"cardiac_output_L_min\":" << qualified_number(t.cardiac_output_L_min, t.input_valid, 2)
             << "}";
    }
    
    json << "],\"count\":" << telemetry_history_.size() << "}";
    return json.str();
}

std::string RestApiServer::handle_control() {
    std::lock_guard<std::mutex> lock(data_mutex_);
    
    std::ostringstream json;
    json << std::fixed << std::setprecision(3);
    json << "{"
         << "\"timestamp\":\"" << current_control_.timestamp << "\","
         << "\"infusion_rate_ml_min\":" << current_control_.infusion_rate << ","
         << "\"rationale\":\"" << escape_json_string(current_control_.rationale) << "\""
         << "}";
    
    return json.str();
}

std::string RestApiServer::handle_state() {
    std::lock_guard<std::mutex> lock(data_mutex_);
    
    std::ostringstream json;
    json << std::fixed << std::setprecision(3);
    json << "{"
         << "\"input_valid\":" << (current_state_.input_valid ? "true" : "false") << ","
         << "\"energy_proxy_source\":\"" << energy_proxy_source_name(current_state_.energy_proxy_source) << "\","
         << "\"hydration_pct\":" << qualified_number(current_state_.hydration_pct, current_state_.input_valid, 3) << ","
         << "\"energy_T\":" << qualified_number(current_state_.energy_T, current_state_.input_valid, 3) << ","
         << "\"metabolic_load\":" << qualified_number(current_state_.metabolic_load, current_state_.input_valid, 3) << ","
         << "\"cardiac_reserve\":" << qualified_number(current_state_.cardiac_reserve, current_state_.input_valid, 3) << ","
         << "\"risk_score\":" << qualified_number(current_state_.risk_score, current_state_.input_valid, 3)
         << "}";
    
    return json.str();
}

std::string RestApiServer::handle_alerts() {
    std::lock_guard<std::mutex> lock(data_mutex_);
    
    std::ostringstream json;
    json << "{\"alerts\":[";
    
    for (size_t i = 0; i < recent_alerts_.size(); ++i) {
        if (i > 0) json << ",";
        const auto& alert = recent_alerts_[i];
        json << "{"
             << "\"timestamp\":\"" << alert.timestamp << "\","
             << "\"severity\":\"" << alert.severity << "\","
             << "\"message\":\"" << escape_json_string(alert.message) << "\""
             << "}";
    }
    
    json << "],\"count\":" << recent_alerts_.size() << "}";
    return json.str();
}

std::string RestApiServer::handle_config() {
    std::lock_guard<std::mutex> lock(data_mutex_);
    
    std::ostringstream json;
    json << "{\"config\":{";
    
    bool first = true;
    for (const auto& pair : current_config_) {
        if (!first) json << ",";
        json << "\"" << escape_json_string(pair.first) << "\":"
             << "\"" << escape_json_string(pair.second) << "\"";
        first = false;
    }
    
    json << "}}";
    return json.str();
}

void RestApiServer::update_telemetry(const ivsys::Telemetry& telemetry) {
    std::lock_guard<std::mutex> lock(data_mutex_);
    
    TelemetrySnapshot snapshot;
    snapshot.hydration_pct = telemetry.hydration_pct;
    snapshot.heart_rate_bpm = telemetry.heart_rate_bpm;
    snapshot.temp_celsius = telemetry.temp_celsius;
    snapshot.spo2_pct = telemetry.spo2_pct;
    snapshot.lactate_mmol = telemetry.lactate_mmol;
    snapshot.cardiac_output_L_min = telemetry.cardiac_output_L_min;
    snapshot.timestamp = get_current_timestamp();
    snapshot.input_valid = valid_simulation_telemetry(telemetry);
    
    current_telemetry_ = snapshot;
    
    // Add to history, keep last 1000
    telemetry_history_.push_back(snapshot);
    if (telemetry_history_.size() > 1000) {
        telemetry_history_.erase(telemetry_history_.begin());
    }
}

void RestApiServer::update_patient_state(const ivsys::PatientState& state) {
    std::lock_guard<std::mutex> lock(data_mutex_);
    
    current_state_.hydration_pct = state.hydration_pct;
    current_state_.energy_T = state.energy_T;
    current_state_.metabolic_load = state.metabolic_load;
    current_state_.cardiac_reserve = state.cardiac_reserve;
    current_state_.risk_score = state.risk_score;
    current_state_.input_valid = state.input_valid;
    current_state_.energy_proxy_source = state.energy_proxy_source;
}

void RestApiServer::update_control_output(double infusion_rate, const std::string& rationale) {
    std::lock_guard<std::mutex> lock(data_mutex_);
    
    current_control_.infusion_rate = infusion_rate;
    current_control_.rationale = rationale;
    current_control_.timestamp = get_current_timestamp();
}

void RestApiServer::add_alert(const std::string& severity, const std::string& message) {
    std::lock_guard<std::mutex> lock(data_mutex_);
    
    AlertRecord alert;
    alert.severity = severity;
    alert.message = message;
    alert.timestamp = get_current_timestamp();
    
    recent_alerts_.push_back(alert);
    
    // Keep only last 100 alerts
    if (recent_alerts_.size() > 100) {
        recent_alerts_.erase(recent_alerts_.begin());
    }
}

void RestApiServer::update_config(const std::map<std::string, std::string>& config) {
    std::lock_guard<std::mutex> lock(data_mutex_);
    current_config_ = config;
}

std::string RestApiServer::build_http_response(int status_code, const std::string& body,
                                               const std::string& content_type) {
    std::ostringstream response;
    
    std::string status_text;
    switch (status_code) {
        case 200: status_text = "OK"; break;
        case 400: status_text = "Bad Request"; break;
        case 404: status_text = "Not Found"; break;
        case 405: status_text = "Method Not Allowed"; break;
        case 500: status_text = "Internal Server Error"; break;
        default: status_text = "Unknown"; break;
    }
    
    response << "HTTP/1.1 " << status_code << " " << status_text << "\r\n"
             << "Content-Type: " << content_type << "\r\n"
             << "Content-Length: " << body.length() << "\r\n"
             << "Access-Control-Allow-Origin: *\r\n"
             << "Connection: close\r\n"
             << "\r\n"
             << body;
    
    return response.str();
}

std::string RestApiServer::build_json_error(const std::string& error) {
    std::ostringstream json;
    json << "{\"error\":\"" << escape_json_string(error) << "\"}";
    return json.str();
}

std::string RestApiServer::get_current_timestamp() {
    auto now = std::chrono::system_clock::now();
    auto time_t_now = std::chrono::system_clock::to_time_t(now);
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        now.time_since_epoch()) % 1000;
    
    std::ostringstream oss;
    oss << std::put_time(std::gmtime(&time_t_now), "%Y-%m-%dT%H:%M:%S");
    oss << '.' << std::setfill('0') << std::setw(3) << ms.count() << 'Z';
    
    return oss.str();
}

std::string RestApiServer::escape_json_string(const std::string& str) {
    std::ostringstream escaped;
    for (char c : str) {
        switch (c) {
            case '"': escaped << "\\\""; break;
            case '\\': escaped << "\\\\"; break;
            case '\n': escaped << "\\n"; break;
            case '\r': escaped << "\\r"; break;
            case '\t': escaped << "\\t"; break;
            default: escaped << c; break;
        }
    }
    return escaped.str();
}

} // namespace ivsys
