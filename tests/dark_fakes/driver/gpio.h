#ifndef DARK_FAKE_GPIO_H
#define DARK_FAKE_GPIO_H
using gpio_num_t = int;
using esp_err_t = int;
enum gpio_pull_mode_t { GPIO_FLOATING, GPIO_PULLUP_ONLY, GPIO_PULLDOWN_ONLY };
static const esp_err_t ESP_OK = 0;
inline esp_err_t gpio_set_pull_mode(gpio_num_t, gpio_pull_mode_t) { return ESP_OK; }
#endif
